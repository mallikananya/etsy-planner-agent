from __future__ import annotations

import json
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from planner_generator.creative_system.brand_policy import BrandPolicy
from planner_generator.creative_system.design_profiles import (
    DesignProfile,
    DesignProfileRegistry,
    load_design_profile,
    load_design_profile_registry,
)
from planner_generator.creative_system.palettes import ColorPalette


ROOT = Path(__file__).resolve().parents[2]


def test_atelier_aurelia_policy_is_an_immutable_quality_policy() -> None:
    policy = BrandPolicy.load(
        ROOT / "creative_profiles" / "atelier_aurelia.v1.brand-policy.json"
    )

    assert policy.policy_id == "atelier_aurelia.v1"
    assert policy.brand_name == "Atelier Aurelia"
    assert policy.require_identity_match is True
    assert policy.require_approved_assets is True
    assert policy.require_traceable_mockups is True
    assert "unsupported_claims" in policy.prohibited_behaviors
    assert "keyword_stuffed_titles" in policy.prohibited_behaviors
    with pytest.raises(FrozenInstanceError):
        policy.brand_name = "Changed"  # type: ignore[misc]
    assert BrandPolicy.from_dict(policy.to_dict()) == policy


@pytest.mark.parametrize(
    "field_name",
    (
        "require_identity_match",
        "require_approved_assets",
        "require_traceable_mockups",
        "require_thumbnail_hierarchy",
        "require_emotional_promise",
    ),
)
def test_parent_brand_mandatory_safeguards_cannot_be_disabled(
    field_name: str,
) -> None:
    policy = BrandPolicy.load(
        ROOT / "creative_profiles" / "atelier_aurelia.v1.brand-policy.json"
    ).to_dict()
    policy[field_name] = False

    with pytest.raises(ValueError, match="must remain enabled"):
        BrandPolicy.from_dict(policy)


def test_parent_brand_policy_tokens_match_schema_identifiers() -> None:
    policy = BrandPolicy.load(
        ROOT / "creative_profiles" / "atelier_aurelia.v1.brand-policy.json"
    ).to_dict()
    policy["required_principles"] = ["not an identifier <tag>"]

    with pytest.raises(ValueError, match="required principle"):
        BrandPolicy.from_dict(policy)


def test_three_collection_profiles_are_deterministic_and_visibly_distinct() -> None:
    registry = load_design_profile_registry(ROOT / "creative_profiles")

    assert registry.profile_ids == (
        "academic_editorial.v1",
        "modern_business.v1",
        "warm_home_management.v1",
    )
    profiles = registry.profiles
    assert len({profile.palette.primary for profile in profiles}) == 3
    assert len({profile.composition.grid_id for profile in profiles}) == 3
    assert len({profile.typography.role("product_title").font_token for profile in profiles}) == 3
    assert len({profile.composition.corner_style for profile in profiles}) >= 2
    assert all(profile.parent_brand_policy_id == "atelier_aurelia.v1" for profile in profiles)
    assert "small_business_branding" in registry.require("modern_business.v1").buyer_fit.niches
    assert registry.require("modern_business.v1").design_profile_id == "modern_business.v1"
    assert registry.get("missing") is None
    with pytest.raises(KeyError, match="Unknown design profile"):
        registry.require("missing")


def test_design_profile_cannot_carry_product_identity_or_content() -> None:
    path = ROOT / "creative_profiles" / "academic_editorial.v1.json"
    payload = json.loads(path.read_text(encoding="utf-8"))

    payload["product_name"] = "SEO changed name"
    with pytest.raises(ValueError, match="unknown fields.*product_name"):
        DesignProfile.from_dict(payload)

    payload.pop("product_name")
    payload["content"] = {"page_title": "Injected"}
    with pytest.raises(ValueError, match="unknown fields.*content"):
        DesignProfile.from_dict(payload)


def test_profile_assets_are_declarative_ids_without_approval_claims() -> None:
    profile = load_design_profile(
        ROOT / "creative_profiles" / "warm_home_management.v1.json"
    )

    assert profile.referenced_asset_ids
    assert all(asset_id.startswith("asset.") for asset_id in profile.referenced_asset_ids)
    assert all(not asset_id.startswith("builtin.") for asset_id in profile.referenced_asset_ids)
    assert "approved" not in profile.to_dict()["assets"]
    assert DesignProfile.from_dict(profile.to_dict()) == profile


def test_design_profile_registry_rejects_duplicates_and_wrong_types() -> None:
    profile = load_design_profile(
        ROOT / "creative_profiles" / "academic_editorial.v1.json"
    )
    with pytest.raises(ValueError, match="unique"):
        DesignProfileRegistry((profile, profile))
    with pytest.raises(TypeError, match="DesignProfile"):
        DesignProfileRegistry((object(),))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="cannot be empty"):
        DesignProfileRegistry(())


def test_typography_roles_are_closed_and_queryable() -> None:
    profile = load_design_profile(
        ROOT / "creative_profiles" / "modern_business.v1.json"
    )
    assert profile.typography.font_tokens
    assert profile.typography.to_dict()["roles"]["body"]["font_token"].startswith("builtin.")
    with pytest.raises(KeyError, match="Unknown typography role"):
        profile.typography.role("marketing_title")


def test_palette_rejects_invalid_or_low_contrast_pairs() -> None:
    with pytest.raises(ValueError, match="hex color"):
        ColorPalette(
            primary=("red",),
            secondary=("#FFFFFF",),
            accents=("#005FCC",),
            neutrals=("#111111",),
            contrast_pairs=(("#111111", "#FFFFFF"),),
            prohibited_combinations=(),
        )

    with pytest.raises(ValueError, match="contrast ratio"):
        ColorPalette(
            primary=("#777777",),
            secondary=("#FFFFFF",),
            accents=("#005FCC",),
            neutrals=("#888888",),
            contrast_pairs=(("#777777", "#888888"),),
            prohibited_combinations=(),
        )


def test_profile_rejects_invalid_density_and_duplicate_json_keys(tmp_path: Path) -> None:
    path = ROOT / "creative_profiles" / "academic_editorial.v1.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["composition"]["density_range"] = [0.8, 0.5]
    with pytest.raises(ValueError, match="density_range"):
        DesignProfile.from_dict(payload)

    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["buyer_fit"]["emotional_attributes"] = ["Not identifier phrase"]
    with pytest.raises(ValueError, match="emotional attribute"):
        DesignProfile.from_dict(payload)

    duplicate = tmp_path / "duplicate.json"
    duplicate.write_text('{"design_profile_id":"one","design_profile_id":"two"}', encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        load_design_profile(duplicate)

    non_finite = tmp_path / "non-finite.json"
    non_finite.write_text('{"value": NaN}', encoding="utf-8")
    with pytest.raises(ValueError, match="finite"):
        load_design_profile(non_finite)


def test_profile_loader_enforces_bounded_inputs(tmp_path: Path) -> None:
    oversized = tmp_path / "oversized.json"
    oversized.write_bytes(b" " * 1_048_577)

    with pytest.raises(ValueError, match="byte limit"):
        load_design_profile(oversized)


def test_registry_loader_binds_profiles_to_parent_brand_policy(tmp_path: Path) -> None:
    source_directory = ROOT / "creative_profiles"
    for source in source_directory.glob("*.json"):
        (tmp_path / source.name).write_bytes(source.read_bytes())
    profile_path = tmp_path / "modern_business.v1.json"
    payload = json.loads(profile_path.read_text(encoding="utf-8"))
    payload["parent_brand_policy_id"] = "unknown_policy.v1"
    profile_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="parent brand policy"):
        load_design_profile_registry(tmp_path)
