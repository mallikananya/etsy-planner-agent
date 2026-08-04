from types import SimpleNamespace

import pytest

from planner_generator.copywriting_engine.pipeline import generate_copy
from planner_generator.etsy_listing_asset_generator.pipeline import generate_listing_assets
from planner_generator.etsy_publisher.pipeline import prepare_draft_payload, publish_live
from planner_generator.exports.bundle_exporter import LegacyGenerationDisabledError
from planner_generator.listing_assets.carousel import write_etsy_listing_carousel
from planner_generator.listing_assets.previews import write_listing_preview_assets


@pytest.mark.parametrize(
    "operation",
    [
        lambda root, context: generate_copy(context),
        lambda root, context: generate_listing_assets(context),
        lambda root, context: prepare_draft_payload(context),
        lambda root, context: publish_live(context, root / "payload.json", True),
        lambda root, context: write_etsy_listing_carousel(
            root, object(), object(), []
        ),
        lambda root, context: write_listing_preview_assets(
            root, object(), object(), []
        ),
    ],
)
def test_legacy_commercial_entrypoints_fail_before_side_effects(
    operation, tmp_path
) -> None:
    context = SimpleNamespace(output_dir=tmp_path, output_root=tmp_path)

    with pytest.raises(LegacyGenerationDisabledError, match="disabled in Phase 1"):
        operation(tmp_path, context)

    assert list(tmp_path.iterdir()) == []
