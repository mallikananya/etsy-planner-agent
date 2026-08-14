"""Exact-byte and archive-safety preflight for release candidates."""

from __future__ import annotations

import io
import struct
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Dict, Tuple
from zipfile import BadZipFile, ZipFile

from planner_generator.campaign.io import confined_file_bytes
from planner_generator.release.models import ArtifactBinding, CustomerFile, ListingImage, ReleaseCandidate


ETSY_DIGITAL_FILE_MAX_BYTES = 20 * 1024 * 1024
ETSY_LISTING_IMAGE_MAX_BYTES = 20 * 1024 * 1024
FORBIDDEN_MEMBER_NAMES = frozenset(
    {
        ".ds_store",
        ".env",
        "desktop.ini",
        "oauth_state.json",
        "oauth_tokens.json",
        "thumbs.db",
    }
)
FORBIDDEN_MEMBER_PARTS = frozenset({"__macosx", "cache", "caches", "credentials", "secrets", "tokens"})


class ReleaseValidationError(ValueError):
    """Raised when an immutable release no longer matches its exact files."""


@dataclass(frozen=True)
class ReleasePreflightReport:
    release_id: str
    release_sha256: str
    decision: str
    verified_artifact_ids: Tuple[str, ...]
    failures: Tuple[str, ...]
    publication_performed: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": "1.0",
            "release_id": self.release_id,
            "release_sha256": self.release_sha256,
            "decision": self.decision,
            "verified_artifact_ids": list(self.verified_artifact_ids),
            "failures": list(self.failures),
            "publication_performed": self.publication_performed,
        }


def validate_release_candidate(
    candidate: ReleaseCandidate,
    artifact_root: str | Path,
) -> ReleasePreflightReport:
    """Verify every uploadable byte through explicitly addressed artifact paths."""

    if not isinstance(candidate, ReleaseCandidate):
        raise TypeError("candidate must be a ReleaseCandidate.")
    root = Path(artifact_root)
    if root.is_symlink() or not root.is_dir():
        raise ReleaseValidationError("Artifact root must be an existing non-symlink directory.")

    verified = []
    seen_ids: set[str] = set()
    for item in candidate.customer_files:
        _require_new_artifact_id(item.artifact_id, seen_ids)
        content = _verified_bytes(root, item, max_bytes=ETSY_DIGITAL_FILE_MAX_BYTES)
        _validate_customer_file(item, content)
        verified.append(item.artifact_id)

    for image in candidate.listing_images:
        _require_new_artifact_id(image.artifact_id, seen_ids)
        content = _verified_bytes(root, image, max_bytes=ETSY_LISTING_IMAGE_MAX_BYTES)
        _validate_image(image, content)
        verified.append(image.artifact_id)

    _require_new_artifact_id(candidate.instructions.artifact_id, seen_ids)
    instructions = _verified_bytes(root, candidate.instructions, max_bytes=ETSY_DIGITAL_FILE_MAX_BYTES)
    if not instructions.startswith(b"%PDF-"):
        raise ReleaseValidationError(
            "{} instructions are not a valid PDF payload.".format(candidate.instructions.artifact_id)
        )
    verified.append(candidate.instructions.artifact_id)

    return ReleasePreflightReport(
        release_id=candidate.release_id,
        release_sha256=candidate.release_sha256,
        decision="PASS",
        verified_artifact_ids=tuple(verified),
        failures=(),
    )


def _require_new_artifact_id(artifact_id: str, seen: set[str]) -> None:
    if artifact_id in seen:
        raise ReleaseValidationError("Duplicate release artifact ID: {}.".format(artifact_id))
    seen.add(artifact_id)


def _verified_bytes(
    root: Path,
    item: CustomerFile | ListingImage | ArtifactBinding,
    *,
    max_bytes: int,
) -> bytes:
    try:
        content = confined_file_bytes(
            root,
            item.path,
            expected_sha256=item.content_hash,
            max_bytes=max_bytes,
        )
    except ValueError as exc:
        detail = "hash mismatch" if "hash" in str(exc).lower() else str(exc)
        raise ReleaseValidationError("{} failed exact artifact verification: {}.".format(item.artifact_id, detail)) from exc
    expected_size = getattr(item, "file_size", None)
    if expected_size is not None and len(content) != expected_size:
        raise ReleaseValidationError("{} file size does not match the release candidate.".format(item.artifact_id))
    return content


def _validate_customer_file(item: CustomerFile, content: bytes) -> None:
    suffix = PurePosixPath(item.path).suffix.lower()
    if suffix == ".zip":
        _validate_zip(item.artifact_id, content)
        return
    if suffix == ".pdf" and content.startswith(b"%PDF-"):
        return
    raise ReleaseValidationError(
        "{} uses an unsupported or invalid customer-file format.".format(item.artifact_id)
    )


def _validate_zip(artifact_id: str, content: bytes) -> None:
    try:
        with ZipFile(io.BytesIO(content), "r") as archive:
            members = archive.infolist()
            if not members:
                raise ReleaseValidationError("{} customer ZIP is empty.".format(artifact_id))
            for member in members:
                _validate_zip_member(member.filename)
                if member.file_size > ETSY_DIGITAL_FILE_MAX_BYTES:
                    raise ReleaseValidationError("ZIP member exceeds the configured file-size limit.")
            corrupt = archive.testzip()
            if corrupt is not None:
                raise ReleaseValidationError("Customer ZIP contains a corrupt member: {}.".format(corrupt))
    except BadZipFile as exc:
        raise ReleaseValidationError("{} is not a readable ZIP archive.".format(artifact_id)) from exc


def _validate_zip_member(name: str) -> None:
    path = PurePosixPath(name)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ReleaseValidationError("unsafe ZIP member path: {}.".format(name))
    lowered = tuple(part.lower() for part in path.parts)
    if (
        any(part.startswith(".") for part in path.parts)
        or any(part in FORBIDDEN_MEMBER_PARTS for part in lowered)
        or lowered[-1] in FORBIDDEN_MEMBER_NAMES
        or "oauth" in lowered[-1]
        or "credential" in lowered[-1]
    ):
        raise ReleaseValidationError("forbidden ZIP member: {}.".format(name))


def _validate_image(image: ListingImage, content: bytes) -> None:
    dimensions = _png_dimensions(content)
    if dimensions is None:
        raise ReleaseValidationError("{} is not a supported PNG listing image.".format(image.artifact_id))
    if dimensions != (image.width, image.height):
        raise ReleaseValidationError("{} dimensions do not match the release candidate.".format(image.artifact_id))


def _png_dimensions(content: bytes) -> Tuple[int, int] | None:
    if len(content) < 24 or content[:8] != b"\x89PNG\r\n\x1a\n" or content[12:16] != b"IHDR":
        return None
    width, height = struct.unpack(">II", content[16:24])
    if width < 1 or height < 1:
        return None
    return width, height
