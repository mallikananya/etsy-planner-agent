from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from planner_generator.content_profiles.registry import load_content_profile_registry
from planner_generator.content_profiles.resolution import resolve_content_profile
from planner_generator.product_families.registry import load_product_family_registry
from planner_generator.templates.compatibility import CompatibilityRequest
from planner_generator.templates.registry import load_template_registry


ROOT = Path(__file__).resolve().parents[2]
ALL_FORMATS = {"us_letter_print", "a4_print", "tablet_4_3", "low_ink"}


def test_template_manifest_schema_validates_every_configured_manifest() -> None:
    schema = json.loads(
        (ROOT / "schemas" / "template_manifest.schema.json").read_text(encoding="utf-8")
    )
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    registry = load_template_registry(ROOT / "templates")

    for manifest in registry.templates:
        validator.validate(manifest.to_dict())


def test_production_registry_covers_three_families_and_all_phase3_formats() -> None:
    registry = load_template_registry(ROOT / "templates")
    required_roles = {
        "dated_navigable_planner": {
            "cover",
            "index",
            "monthly_calendar",
            "weekly_schedule",
            "academic_year_overview",
            "semester_overview",
            "assignment_tracker",
        },
        "guided_workbook": {
            "cover",
            "workbook_index",
            "guided_exercise",
            "action_plan",
            "brand_foundations_exercise",
            "audience_profile",
            "brand_voice_exercise",
            "visual_direction_checklist",
        },
        "tracker_and_log": {
            "cover",
            "bundle_index",
            "tracker",
            "checklist",
            "home_dashboard",
            "cleaning_tracker",
            "maintenance_log",
            "household_checklist",
        },
    }
    coverage = {
        family: {
            manifest.page_role: set(manifest.supported_formats)
            for manifest in registry.production_templates
            if family in manifest.supported_product_families
        }
        for family in (
            "dated_navigable_planner",
            "guided_workbook",
            "tracker_and_log",
        )
    }

    assert all(
        required_roles[family].issubset(role_coverage)
        for family, role_coverage in coverage.items()
    )
    assert all(
        formats == ALL_FORMATS
        for role_coverage in coverage.values()
        for formats in role_coverage.values()
    )


def test_schema_rejects_customer_identity_and_unknown_maturity() -> None:
    schema = json.loads(
        (ROOT / "schemas" / "template_manifest.schema.json").read_text(encoding="utf-8")
    )
    payload = load_template_registry(ROOT / "templates").templates[0].to_dict()
    payload["product_name"] = "Injected identity"
    payload["maturity"] = "etsy_ready"

    errors = list(Draft202012Validator(schema).iter_errors(payload))

    assert errors


def test_schema_matches_runtime_production_metadata_gate() -> None:
    schema = json.loads(
        (ROOT / "schemas" / "template_manifest.schema.json").read_text(encoding="utf-8")
    )
    payload = load_template_registry(ROOT / "templates").production_templates[0].to_dict()
    payload["validated_reference_patterns"] = []

    errors = list(Draft202012Validator(schema).iter_errors(payload))

    assert errors


def test_real_family_and_content_requirements_have_autonomous_template_coverage() -> None:
    families = load_product_family_registry(ROOT / "specs" / "product_families")
    profiles = load_content_profile_registry(ROOT / "specs" / "content_profiles")
    templates = load_template_registry(ROOT / "templates")
    combinations = (
        (
            "dated_navigable_planner",
            "student_planning",
            "academic_editorial.v1",
        ),
        ("guided_workbook", "small_business_branding", "modern_business.v1"),
        ("tracker_and_log", "home_management", "warm_home_management.v1"),
    )

    for family_id, niche_id, design_profile_id in combinations:
        family = families.require(family_id)
        profile = profiles.require(niche_id)
        requirements = resolve_content_profile(family, profile)
        for page_role in requirements.required_page_roles:
            matches = templates.compatible(
                CompatibilityRequest(
                    product_family_id=family_id,
                    niche_id=niche_id,
                    page_role=page_role,
                    required_format_ids=family.supported_format_ids,
                    design_profile_id=design_profile_id,
                    available_asset_ids=(),
                    available_reference_patterns=requirements.reference_patterns,
                    autonomous=True,
                )
            )
            assert matches, "{} lacks production coverage for {}".format(
                family_id, page_role
            )
