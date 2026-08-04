from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from planner_generator.artifacts import (
    ArtifactManifest,
    ArtifactProvenance,
    ArtifactStore,
    ProductRunPaths,
)


SPEC_SHA = hashlib.sha256(b"spec").hexdigest()
SOURCE_SHA = hashlib.sha256(b"source").hexdigest()


def test_store_writes_exact_asset_record_and_publishes_canonical_manifest(tmp_path: Path) -> None:
    paths = ProductRunPaths(tmp_path, "weekly-kit", "r1", "run-001")
    store = ArtifactStore(paths)
    payload = b"%PDF-1.7\r\nexact-render\x00"
    provenance = ArtifactProvenance(
        source_asset_id="spec-source",
        source_sha256=SOURCE_SHA,
        page_number=1,
        derivation="rendered_from_canonical_page",
    )

    record = store.put_bytes(
        payload,
        asset_id="us-letter-pdf",
        kind="canonical_pdf",
        media_type="application/pdf",
        relative_path="canonical/pdf/us-letter/weekly-kit.pdf",
        license="proprietary",
        provenance=provenance,
    )
    manifest = store.build_manifest(SPEC_SHA, (record,))
    manifest_path = store.publish_manifest(manifest)

    assert record.sha256 == hashlib.sha256(payload).hexdigest()
    assert record.size_bytes == len(payload)
    assert record.provenance == provenance
    assert json.loads(manifest_path.read_text(encoding="utf-8")) == manifest.to_dict()
    assert not list(manifest_path.parent.glob(".*.tmp"))


def test_manifest_is_deeply_immutable_and_rejects_duplicate_assets(tmp_path: Path) -> None:
    paths = ProductRunPaths(tmp_path, "weekly-kit", "r1", "run-001")
    store = ArtifactStore(paths)
    record = store.put_bytes(
        b"png",
        asset_id="preview-1",
        kind="page_preview",
        media_type="image/png",
        relative_path="canonical/previews/us-letter/page-0001.png",
        license="proprietary",
    )

    with pytest.raises(ValueError, match="Duplicate asset_id"):
        ArtifactManifest(
            schema_version="1.0.0",
            product_id="weekly-kit",
            revision="r1",
            run_id="run-001",
            spec_sha256=SPEC_SHA,
            assets=(record, record),
        )


def test_manifest_publication_fails_before_replace_when_asset_changed(tmp_path: Path) -> None:
    paths = ProductRunPaths(tmp_path, "weekly-kit", "r1", "run-001")
    store = ArtifactStore(paths)
    record = store.put_bytes(
        b"first",
        asset_id="preview-1",
        kind="page_preview",
        media_type="image/png",
        relative_path="canonical/previews/us-letter/page-0001.png",
        license="proprietary",
    )
    manifest = store.build_manifest(SPEC_SHA, (record,))
    asset_path = paths.run_root / record.relative_path
    asset_path.write_bytes(b"tampered")

    with pytest.raises(ValueError, match="hash mismatch"):
        store.publish_manifest(manifest)

    assert not paths.artifact_manifest_path.exists()


def test_manifest_coordinates_must_match_store(tmp_path: Path) -> None:
    store = ArtifactStore(ProductRunPaths(tmp_path, "weekly-kit", "r1", "run-001"))
    wrong = ArtifactManifest(
        schema_version="1.0.0",
        product_id="different-product",
        revision="r1",
        run_id="run-001",
        spec_sha256=SPEC_SHA,
        assets=(),
    )

    with pytest.raises(ValueError, match="coordinates"):
        store.publish_manifest(wrong)


@pytest.mark.parametrize("relative_path", ["/absolute.pdf", "../escape.pdf", "canonical/../../escape.pdf"])
def test_store_rejects_unsafe_relative_paths(tmp_path: Path, relative_path: str) -> None:
    store = ArtifactStore(ProductRunPaths(tmp_path, "weekly-kit", "r1", "run-001"))

    with pytest.raises(ValueError, match="relative_path"):
        store.put_bytes(
            b"payload",
            asset_id="unsafe",
            kind="canonical_pdf",
            media_type="application/pdf",
            relative_path=relative_path,
            license="proprietary",
        )


@pytest.mark.parametrize(
    "license_id", ["", "unknown", "MIT or proprietary", "free commercial use"]
)
def test_store_rejects_missing_or_ambiguous_license(tmp_path: Path, license_id: str) -> None:
    store = ArtifactStore(ProductRunPaths(tmp_path, "weekly-kit", "r1", "run-001"))

    with pytest.raises(ValueError, match="license|ambiguous"):
        store.put_bytes(
            b"payload",
            asset_id="unlicensed",
            kind="canonical_pdf",
            media_type="application/pdf",
            relative_path="canonical/file.pdf",
            license=license_id,
        )


def test_store_rejects_symlinked_artifact_parent(tmp_path: Path) -> None:
    paths = ProductRunPaths(tmp_path / "output", "weekly-kit", "r1", "run-001")
    store = ArtifactStore(paths)
    outside = tmp_path / "outside"
    outside.mkdir()
    (paths.run_root / "canonical").symlink_to(outside, target_is_directory=True)

    with pytest.raises(ValueError, match="symlink"):
        store.put_bytes(
            b"payload",
            asset_id="unsafe",
            kind="canonical_pdf",
            media_type="application/pdf",
            relative_path="canonical/file.pdf",
            license="generated",
        )

    assert not (outside / "file.pdf").exists()
