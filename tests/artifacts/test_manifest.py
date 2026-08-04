from __future__ import annotations

import hashlib

import pytest

from planner_generator.artifacts import ArtifactManifest, AssetRecord


def test_manifest_and_asset_record_round_trip_without_hash_normalization() -> None:
    digest = hashlib.sha256(b"exact").hexdigest()
    record = AssetRecord(
        asset_id="preview-1",
        kind="page_preview",
        media_type="image/png",
        relative_path="canonical/previews/us-letter/page-0001.png",
        size_bytes=5,
        sha256=digest,
        product_id="weekly-kit",
        revision="r1",
        run_id="run-001",
        license="proprietary",
    )
    manifest = ArtifactManifest(
        schema_version="1.0.0",
        product_id="weekly-kit",
        revision="r1",
        run_id="run-001",
        spec_sha256=hashlib.sha256(b"spec").hexdigest(),
        assets=(record,),
    )

    assert ArtifactManifest.from_dict(manifest.to_dict()) == manifest


def test_asset_record_rejects_noncanonical_uppercase_hash() -> None:
    with pytest.raises(ValueError, match="lowercase hexadecimal"):
        AssetRecord(
            asset_id="preview-1",
            kind="page_preview",
            media_type="image/png",
            relative_path="canonical/preview.png",
            size_bytes=5,
            sha256=hashlib.sha256(b"exact").hexdigest().upper(),
            product_id="weekly-kit",
            revision="r1",
            run_id="run-001",
            license="proprietary",
        )


def test_asset_record_from_dict_does_not_coerce_boolean_size() -> None:
    with pytest.raises(ValueError, match="size_bytes"):
        AssetRecord.from_dict(
            {
                "asset_id": "preview-1",
                "kind": "page_preview",
                "media_type": "image/png",
                "relative_path": "canonical/preview.png",
                "size_bytes": True,
                "sha256": hashlib.sha256(b"x").hexdigest(),
                "product_id": "weekly-kit",
                "revision": "r1",
                "run_id": "run-001",
                "license": "proprietary",
                "provenance": None,
            }
        )
