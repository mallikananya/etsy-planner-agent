from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional, Tuple

from planner_generator.product_specification.validation import (
    require_object_fields,
    require_unique,
    validate_identifier,
    validate_license,
    validate_media_type,
    validate_relative_path,
    validate_sha256,
)


CURRENT_MANIFEST_SCHEMA_VERSION = "1.0.0"


@dataclass(frozen=True)
class ArtifactProvenance:
    source_asset_id: str
    source_sha256: str
    page_number: Optional[int]
    derivation: str

    def __post_init__(self) -> None:
        validate_identifier(self.source_asset_id, "source_asset_id")
        validate_sha256(self.source_sha256, "source_sha256")
        if self.page_number is not None and (
            isinstance(self.page_number, bool)
            or not isinstance(self.page_number, int)
            or self.page_number < 1
        ):
            raise ValueError("Provenance page_number must be null or a positive integer.")
        if not isinstance(self.derivation, str) or not self.derivation.strip():
            raise ValueError("Provenance derivation must not be empty.")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ArtifactProvenance":
        require_object_fields(
            data,
            ("source_asset_id", "source_sha256", "page_number", "derivation"),
            label="artifact provenance",
        )
        return cls(
            source_asset_id=data["source_asset_id"],
            source_sha256=data["source_sha256"],
            page_number=data.get("page_number"),
            derivation=data["derivation"],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_asset_id": self.source_asset_id,
            "source_sha256": self.source_sha256,
            "page_number": self.page_number,
            "derivation": self.derivation,
        }


@dataclass(frozen=True)
class AssetRecord:
    asset_id: str
    kind: str
    media_type: str
    relative_path: str
    size_bytes: int
    sha256: str
    product_id: str
    revision: str
    run_id: str
    license: str
    provenance: Optional[ArtifactProvenance] = None

    def __post_init__(self) -> None:
        validate_identifier(self.asset_id, "asset_id")
        validate_identifier(self.kind, "kind")
        validate_media_type(self.media_type)
        object.__setattr__(
            self, "relative_path", validate_relative_path(self.relative_path, "relative_path")
        )
        if isinstance(self.size_bytes, bool) or not isinstance(self.size_bytes, int) or self.size_bytes < 0:
            raise ValueError("size_bytes must be a non-negative integer.")
        validate_sha256(self.sha256)
        validate_identifier(self.product_id, "product_id")
        validate_identifier(self.revision, "revision")
        validate_identifier(self.run_id, "run_id")
        object.__setattr__(self, "license", validate_license(self.license))
        if self.provenance is not None and not isinstance(self.provenance, ArtifactProvenance):
            raise TypeError("provenance must be an ArtifactProvenance or None.")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AssetRecord":
        require_object_fields(
            data,
            (
                "asset_id",
                "kind",
                "media_type",
                "relative_path",
                "size_bytes",
                "sha256",
                "product_id",
                "revision",
                "run_id",
                "license",
                "provenance",
            ),
            label="asset record",
        )
        return cls(
            asset_id=data["asset_id"],
            kind=data["kind"],
            media_type=data["media_type"],
            relative_path=data["relative_path"],
            size_bytes=data["size_bytes"],
            sha256=data["sha256"],
            product_id=data["product_id"],
            revision=data["revision"],
            run_id=data["run_id"],
            license=data.get("license"),
            provenance=(
                ArtifactProvenance.from_dict(data["provenance"])
                if data.get("provenance") is not None
                else None
            ),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "asset_id": self.asset_id,
            "kind": self.kind,
            "media_type": self.media_type,
            "relative_path": self.relative_path,
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
            "product_id": self.product_id,
            "revision": self.revision,
            "run_id": self.run_id,
            "license": self.license,
            "provenance": self.provenance.to_dict() if self.provenance is not None else None,
        }


@dataclass(frozen=True)
class ArtifactManifest:
    schema_version: str
    product_id: str
    revision: str
    run_id: str
    spec_sha256: str
    assets: Tuple[AssetRecord, ...]

    def __post_init__(self) -> None:
        if self.schema_version != CURRENT_MANIFEST_SCHEMA_VERSION:
            raise ValueError(
                "Unsupported manifest schema_version '{}'; expected '{}'.".format(
                    self.schema_version, CURRENT_MANIFEST_SCHEMA_VERSION
                )
            )
        validate_identifier(self.product_id, "product_id")
        validate_identifier(self.revision, "revision")
        validate_identifier(self.run_id, "run_id")
        validate_sha256(self.spec_sha256, "spec_sha256")
        assets = tuple(self.assets)
        if any(not isinstance(item, AssetRecord) for item in assets):
            raise TypeError("assets must contain only AssetRecord values.")
        require_unique([item.asset_id for item in assets], "asset_id")
        require_unique([item.relative_path for item in assets], "relative_path")
        expected_coordinates = (self.product_id, self.revision, self.run_id)
        for asset in assets:
            if (asset.product_id, asset.revision, asset.run_id) != expected_coordinates:
                raise ValueError("Asset record coordinates must match artifact manifest coordinates.")
        object.__setattr__(self, "assets", assets)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ArtifactManifest":
        require_object_fields(
            data,
            ("schema_version", "product_id", "revision", "run_id", "spec_sha256", "assets"),
            label="artifact manifest",
        )
        return cls(
            schema_version=data["schema_version"],
            product_id=data["product_id"],
            revision=data["revision"],
            run_id=data["run_id"],
            spec_sha256=data["spec_sha256"],
            assets=tuple(AssetRecord.from_dict(item) for item in data.get("assets", ())),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "product_id": self.product_id,
            "revision": self.revision,
            "run_id": self.run_id,
            "spec_sha256": self.spec_sha256,
            "assets": [item.to_dict() for item in self.assets],
        }
