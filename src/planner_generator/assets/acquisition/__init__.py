from __future__ import annotations

import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from planner_generator.assets.models import AssetDecision, AssetRecord
from planner_generator.assets.licensing import MAX_ASSET_BYTES, validate_png_bytes
from planner_generator.assets.policy import evaluate_asset


@dataclass(frozen=True)
class AcquiredAsset:
    record: AssetRecord
    path: Path


class AssetAcquisitionService:
    """Persist already-retrieved candidate bytes without following filesystem links."""

    def __init__(self, registry_root: str | Path) -> None:
        self._registry_root = Path(registry_root)

    def acquire(self, record: AssetRecord, content: bytes) -> AcquiredAsset:
        if not isinstance(record, AssetRecord):
            raise TypeError("record must be an AssetRecord.")
        if not isinstance(content, bytes):
            raise TypeError("content must be exact immutable bytes.")
        if len(content) > MAX_ASSET_BYTES:
            raise ValueError("Asset exceeds the maximum allowed byte size.")
        if record.media_type != "image/png":
            raise ValueError("Phase 2 acquisition accepts only image/png assets.")
        validate_png_bytes(content)
        digest = hashlib.sha256(content).hexdigest()
        if digest != record.content_sha256 or len(content) != record.size_bytes:
            raise ValueError("Asset hash or size does not match its candidate record.")
        if not record.permitted_scopes:
            raise ValueError("Asset candidate does not declare an intended usage scope.")
        policy_result = evaluate_asset(record, record.permitted_scopes[0])
        if policy_result.decision is not AssetDecision.APPROVED:
            raise ValueError(
                "Asset candidate is not approved: {}".format(
                    " ".join(policy_result.reasons)
                )
            )

        destination = self._registry_root / record.relative_path
        resolved_root = self._registry_root.absolute()
        resolved_destination = destination.absolute()
        try:
            resolved_destination.relative_to(resolved_root)
        except ValueError as exc:
            raise ValueError("Asset destination escapes the registry root.") from exc
        _reject_symlink_components(self._registry_root)
        self._registry_root.mkdir(parents=True, exist_ok=True)
        _create_safe_parents(self._registry_root, destination.parent)
        _reject_symlink_components(destination)

        if destination.exists():
            if not destination.is_file() or destination.is_symlink():
                raise ValueError("Asset destination is not a safe regular file.")
            if destination.read_bytes() == content:
                return AcquiredAsset(record, destination)
            raise FileExistsError("Asset destination already contains different bytes.")

        descriptor, temporary_name = tempfile.mkstemp(
            prefix=".{}-".format(destination.name),
            suffix=".tmp",
            dir=str(destination.parent),
        )
        temporary = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            _reject_symlink_components(destination)
            os.replace(str(temporary), str(destination))
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
        return AcquiredAsset(record, destination)


def _create_safe_parents(root: Path, destination_parent: Path) -> None:
    relative = destination_parent.absolute().relative_to(root.absolute())
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("Asset destination contains a symlink.")
        current.mkdir(exist_ok=True)


def _reject_symlink_components(path: Path) -> None:
    current = path
    while True:
        if current.is_symlink():
            raise ValueError("Asset destination contains a symlink.")
        if current == current.parent:
            break
        current = current.parent


__all__ = ("AcquiredAsset", "AssetAcquisitionService", "MAX_ASSET_BYTES")
