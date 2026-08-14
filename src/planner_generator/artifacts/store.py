from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path
from typing import BinaryIO, Optional, Sequence, Tuple, Union

from planner_generator.artifacts.hashing import canonical_json_bytes, sha256_file
from planner_generator.artifacts.models import (
    CURRENT_MANIFEST_SCHEMA_VERSION,
    ArtifactManifest,
    ArtifactProvenance,
    AssetRecord,
)
from planner_generator.artifacts.paths import ProductRunPaths
from planner_generator.product_specification.validation import (
    validate_identifier,
    validate_license,
    validate_media_type,
    validate_relative_path,
    validate_sha256,
)


PathLike = Union[str, Path]


class ArtifactStore:
    """Atomically write run artifacts and publish only fully verified manifests."""

    def __init__(self, paths: ProductRunPaths) -> None:
        self.paths = paths
        self.paths.prepare_run_root()

    def _asset_path(self, relative_path: str) -> Path:
        safe_path = validate_relative_path(relative_path, "relative_path")
        return self.paths.prepare_destination(
            self.paths.run_root.joinpath(*safe_path.split("/"))
        )

    def writable_path(self, relative_path: str) -> Path:
        """Return a prepared in-run destination for a renderer-owned write."""

        return self._asset_path(relative_path)

    @staticmethod
    def _atomic_stream_write(destination: Path, source: BinaryIO) -> Tuple[int, str]:
        destination.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=".{}-".format(destination.name), suffix=".tmp", dir=str(destination.parent)
        )
        temporary_path = Path(temporary_name)
        digest = hashlib.sha256()
        size = 0
        try:
            with os.fdopen(descriptor, "wb") as target:
                while True:
                    chunk = source.read(1024 * 1024)
                    if not chunk:
                        break
                    target.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
                target.flush()
                os.fsync(target.fileno())
            os.replace(str(temporary_path), str(destination))
        except BaseException:
            temporary_path.unlink(missing_ok=True)
            raise
        return size, digest.hexdigest()

    @staticmethod
    def _validate_record_inputs(
        asset_id: str,
        kind: str,
        media_type: str,
        relative_path: str,
        license: str,
    ) -> None:
        validate_identifier(asset_id, "asset_id")
        validate_identifier(kind, "kind")
        validate_media_type(media_type)
        validate_relative_path(relative_path, "relative_path")
        validate_license(license)

    def put_bytes(
        self,
        content: bytes,
        *,
        asset_id: str,
        kind: str,
        media_type: str,
        relative_path: str,
        license: str,
        provenance: Optional[ArtifactProvenance] = None,
    ) -> AssetRecord:
        self._validate_record_inputs(asset_id, kind, media_type, relative_path, license)
        if not isinstance(content, bytes):
            raise TypeError("content must be bytes.")
        import io

        size, digest = self._atomic_stream_write(self._asset_path(relative_path), io.BytesIO(content))
        return self._record(
            asset_id,
            kind,
            media_type,
            relative_path,
            size,
            digest,
            license,
            provenance,
        )

    def put_file(
        self,
        source_path: PathLike,
        *,
        asset_id: str,
        kind: str,
        media_type: str,
        relative_path: str,
        license: str,
        provenance: Optional[ArtifactProvenance] = None,
    ) -> AssetRecord:
        self._validate_record_inputs(asset_id, kind, media_type, relative_path, license)
        with Path(source_path).open("rb") as source:
            size, digest = self._atomic_stream_write(self._asset_path(relative_path), source)
        return self._record(
            asset_id,
            kind,
            media_type,
            relative_path,
            size,
            digest,
            license,
            provenance,
        )

    def record_existing(
        self,
        *,
        asset_id: str,
        kind: str,
        media_type: str,
        relative_path: str,
        license: str,
        provenance: Optional[ArtifactProvenance] = None,
    ) -> AssetRecord:
        self._validate_record_inputs(asset_id, kind, media_type, relative_path, license)
        asset_path = self._asset_path(relative_path)
        if not asset_path.is_file():
            raise FileNotFoundError(asset_path)
        return self._record(
            asset_id,
            kind,
            media_type,
            relative_path,
            asset_path.stat().st_size,
            sha256_file(asset_path),
            license,
            provenance,
        )

    def _record(
        self,
        asset_id: str,
        kind: str,
        media_type: str,
        relative_path: str,
        size_bytes: int,
        sha256: str,
        license: str,
        provenance: Optional[ArtifactProvenance],
    ) -> AssetRecord:
        return AssetRecord(
            asset_id=asset_id,
            kind=kind,
            media_type=media_type,
            relative_path=relative_path,
            size_bytes=size_bytes,
            sha256=sha256,
            product_id=self.paths.product_id,
            revision=self.paths.revision,
            run_id=self.paths.run_id,
            license=license,
            provenance=provenance,
        )

    def build_manifest(
        self, spec_sha256: str, assets: Sequence[AssetRecord]
    ) -> ArtifactManifest:
        validate_sha256(spec_sha256, "spec_sha256")
        return ArtifactManifest(
            schema_version=CURRENT_MANIFEST_SCHEMA_VERSION,
            product_id=self.paths.product_id,
            revision=self.paths.revision,
            run_id=self.paths.run_id,
            spec_sha256=spec_sha256,
            assets=tuple(assets),
        )

    def publish_manifest(self, manifest: ArtifactManifest) -> Path:
        coordinates = (manifest.product_id, manifest.revision, manifest.run_id)
        expected = (self.paths.product_id, self.paths.revision, self.paths.run_id)
        if coordinates != expected:
            raise ValueError("Manifest coordinates do not match artifact store coordinates.")
        for asset in manifest.assets:
            asset_path = self._asset_path(asset.relative_path)
            if not asset_path.is_file():
                raise ValueError("Manifest asset is missing: {}".format(asset.relative_path))
            size = asset_path.stat().st_size
            digest = sha256_file(asset_path)
            if digest != asset.sha256:
                raise ValueError("Manifest asset hash mismatch: {}".format(asset.relative_path))
            if size != asset.size_bytes:
                raise ValueError("Manifest asset size mismatch: {}".format(asset.relative_path))
        payload = canonical_json_bytes(manifest)
        import io

        manifest_path = self.paths.prepare_destination(self.paths.artifact_manifest_path)
        self._atomic_stream_write(manifest_path, io.BytesIO(payload))
        return self.paths.artifact_manifest_path
