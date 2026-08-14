from __future__ import annotations

import copy
from pathlib import Path

import pytest

from planner_generator.planner_specs.models import BundlePageRef, BundleSpec, PageSpec
from planner_generator.product_specification import (
    ProductIdentity,
    adapt_legacy_bundle,
    adapt_legacy_bundle_theme,
)
from planner_generator.theme_engine.models import Theme


def legacy_inputs(page_count: int = 2):
    bundle = BundleSpec(
        id="weekly-kit",
        name="Weekly Kit",
        description="Two useful pages.",
        pages=[BundlePageRef(page="../pages/weekly.json"), BundlePageRef(page="../pages/notes.json")],
        paper_sizes=["letter", "a4"],
        metadata={
            "page_count": page_count,
            "seo_title": "BEST ADHD PLANNER GUARANTEED SALES",
            "opportunity_suggestions": ["adhd", "students"],
        },
    )
    pages = {
        "../pages/weekly.json": PageSpec.from_dict(
            {
                "id": "weekly",
                "page_type": "weekly",
                "title": "Weekly",
                "sections": [{"id": "priorities", "type": "checkbox_list", "title": "Priorities"}],
            }
        ),
        "../pages/notes.json": PageSpec.from_dict(
            {
                "id": "notes",
                "page_type": "notes",
                "title": "Notes",
                "sections": [{"id": "lines", "type": "writing_lines", "title": "Notes"}],
            }
        ),
    }
    theme = Theme.from_dict(
        {
            "id": "neutral",
            "name": "Neutral",
            "colors": {"background": "#fff"},
            "typography": {"title_size": "24"},
            "spacing": {"page_margin": 48},
            "strokes": {"line": 0.5},
        }
    )
    identity = ProductIdentity(
        product_id="weekly-kit",
        product_name="Weekly Kit",
        brand_name="Fixture Studio",
    )
    return bundle, pages, theme, identity


def test_adapter_is_pure_and_uses_explicitly_accepted_bundle_name_not_seo() -> None:
    bundle, pages, theme, identity = legacy_inputs()
    bundle_before = copy.deepcopy(bundle)
    pages_before = copy.deepcopy(pages)
    theme_before = copy.deepcopy(theme)

    spec = adapt_legacy_bundle_theme(
        bundle,
        theme,
        pages,
        accepted_identity=identity,
        revision="r1",
    )

    assert spec.identity.product_name == "Weekly Kit"
    assert spec.identity.product_name != bundle.metadata["seo_title"]
    assert spec.actual_page_count == 2
    assert [item.format_id for item in spec.formats] == ["a4", "us-letter"]
    assert bundle == bundle_before
    assert pages == pages_before
    assert theme == theme_before


def test_adapter_requires_explicit_acceptance_of_exact_bundle_name() -> None:
    bundle, pages, theme, identity = legacy_inputs()
    mismatched = ProductIdentity(identity.product_id, "SEO Alternative", identity.brand_name)

    with pytest.raises(ValueError, match="exactly match legacy bundle name"):
        adapt_legacy_bundle_theme(
            bundle,
            theme,
            pages,
            accepted_identity=mismatched,
            revision="r1",
        )


def test_adapter_rejects_legacy_page_count_contradiction() -> None:
    bundle, pages, theme, identity = legacy_inputs(page_count=3)

    with pytest.raises(ValueError, match="legacy page_count"):
        adapt_legacy_bundle_theme(
            bundle,
            theme,
            pages,
            accepted_identity=identity,
            revision="r1",
        )


def test_legacy_bundle_and_theme_files_adapt_without_rendering() -> None:
    root = Path(__file__).resolve().parents[2]

    spec = adapt_legacy_bundle(
        root / "specs/bundles/wellness_starter.json",
        root / "themes/minimal_neutral.json",
        revision="migration-r1",
    )

    assert spec.identity.product_name == "Wellness Starter Printable Planner"
    assert spec.actual_page_count == 48
    assert [item.format_id for item in spec.formats] == ["a4", "us-letter"]
