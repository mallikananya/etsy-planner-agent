from __future__ import annotations

from planner_generator.templates.compatibility import (
    CompatibilityRequest,
    evaluate_compatibility,
)
from planner_generator.templates.models import TemplateMaturity
from planner_generator.templates.registry import TemplateRegistry

from .helpers import ALL_FORMATS, template_manifest


def _request(**changes: object) -> CompatibilityRequest:
    values: dict[str, object] = {
        "product_family_id": "dated_navigable_planner",
        "niche_id": "student_planning",
        "page_role": "weekly_schedule",
        "required_format_ids": ALL_FORMATS,
        "design_profile_id": "academic_editorial.v1",
        "available_asset_ids": (),
        "available_reference_patterns": ("structured_medium_density",),
        "autonomous": True,
    }
    values.update(changes)
    return CompatibilityRequest(**values)  # type: ignore[arg-type]


def test_compatible_manifest_returns_audit_facts() -> None:
    result = evaluate_compatibility(template_manifest(), _request())

    assert result.compatible is True
    assert result.reasons == ()
    assert "family" in result.matched_dimensions
    assert "all_required_formats" in result.matched_dimensions


def test_unsupported_family_format_profile_asset_and_reference_are_explained() -> None:
    payload = template_manifest().to_dict()
    payload["required_asset_ids"] = ["approved-grid.v1"]
    manifest = template_manifest().from_dict(payload)
    result = evaluate_compatibility(
        manifest,
        _request(
            product_family_id="guided_workbook",
            required_format_ids=("unknown_format",),
            design_profile_id="modern_business.v1",
            available_reference_patterns=(),
        ),
    )

    assert result.compatible is False
    assert result.reasons == tuple(sorted(result.reasons))
    assert any("product family" in reason for reason in result.reasons)
    assert any("format" in reason for reason in result.reasons)
    assert any("design profile" in reason for reason in result.reasons)
    assert any("approved asset" in reason for reason in result.reasons)
    assert any("reference pattern" in reason for reason in result.reasons)


def test_experimental_and_deprecated_templates_cannot_reach_autonomous_runs() -> None:
    experimental = template_manifest(
        "weekly-experimental.v1", maturity=TemplateMaturity.EXPERIMENTAL
    )
    deprecated = template_manifest(
        "weekly-deprecated.v1", maturity=TemplateMaturity.DEPRECATED
    )

    assert evaluate_compatibility(experimental, _request()).compatible is False
    assert evaluate_compatibility(deprecated, _request(autonomous=False)).compatible is False
    assert evaluate_compatibility(
        experimental, _request(autonomous=False)
    ).compatible is True


def test_page_role_and_niche_are_hard_compatibility_boundaries() -> None:
    result = evaluate_compatibility(
        template_manifest(),
        _request(niche_id="teacher_planning", page_role="monthly_calendar"),
    )

    assert result.compatible is False
    assert any("niche" in reason for reason in result.reasons)
    assert any("page role" in reason for reason in result.reasons)


def test_design_profile_template_family_is_a_hard_boundary() -> None:
    result = evaluate_compatibility(
        template_manifest(),
        _request(compatible_template_families=("covers", "monthly")),
    )

    assert result.compatible is False
    assert any("template family 'weekly'" in reason for reason in result.reasons)


def test_registry_compatibility_filter_is_deterministic() -> None:
    registry = TemplateRegistry(
        (
            template_manifest("z-compatible.v1"),
            template_manifest("a-compatible.v1"),
            template_manifest(
                "experimental.v1", maturity=TemplateMaturity.EXPERIMENTAL
            ),
        )
    )

    compatible = registry.compatible(_request())

    assert tuple(item.template_id for item in compatible) == (
        "a-compatible.v1",
        "z-compatible.v1",
    )
