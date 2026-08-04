from __future__ import annotations

from pathlib import Path

from planner_generator.assets.models import AssetSourceType, UsageScope
from planner_generator.assets.registry import load_asset_registry, validate_asset_registry


ROOT = Path(__file__).resolve().parents[2]


def test_three_phase3_motifs_are_code_generated_hash_bound_and_approved() -> None:
    registry = load_asset_registry(ROOT / "specs" / "assets" / "registry.json")

    validate_asset_registry(registry)
    assert registry.asset_ids == (
        "asset.motif.academic-lines.v1",
        "asset.motif.business-grid.v1",
        "asset.motif.home-arch.v1",
    )
    assert len({record.content_sha256 for record in registry.records}) == 3
    for record in registry.records:
        path = ROOT / "assets" / "approved" / record.relative_path
        approved = registry.require_approved(
            record.asset_id,
            UsageScope.PRODUCT_EMBEDDED,
            file_path=path,
        )
        assert approved.source_type is AssetSourceType.CODE_GENERATED
        assert approved.code_provenance is not None
        assert approved.license_id == "generated"
        assert approved.products_using
