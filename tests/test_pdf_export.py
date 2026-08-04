from pathlib import Path

import pytest

from planner_generator.exports.bundle_exporter import LegacyGenerationDisabledError, export_bundle
from planner_generator.product_generation.pipeline import generate_planner_product_files
from planner_generator.product_generator.pipeline import generate_product


ROOT = Path(__file__).resolve().parents[1]


def test_legacy_bundle_export_is_disabled_without_writing_a_product(tmp_path):
    with pytest.raises(LegacyGenerationDisabledError, match="product_compiler"):
        export_bundle(
            ROOT / "specs/bundles/wellness_starter.json",
            object(),
            tmp_path,
        )

    assert list(tmp_path.iterdir()) == []


def test_parallel_product_generation_pipeline_is_disabled(tmp_path):
    with pytest.raises(LegacyGenerationDisabledError, match="canonical product compiler"):
        generate_planner_product_files(object(), object(), [], tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_hard_coded_inventory_pipeline_is_disabled(tmp_path):
    with pytest.raises(LegacyGenerationDisabledError, match="hard-coded product generator"):
        generate_product(object())

    assert list(tmp_path.iterdir()) == []
