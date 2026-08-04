from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from planner_generator.templates.models import LayoutRegion, TemplateManifest, TemplateMaturity

from .helpers import template_manifest


def test_template_manifest_is_immutable_and_round_trips_closed_data() -> None:
    manifest = template_manifest()

    restored = TemplateManifest.from_dict(manifest.to_dict())

    assert restored == manifest
    assert restored.sha256 == manifest.sha256
    assert len(restored.sha256) == 64
    assert isinstance(restored.supported_formats, tuple)
    assert isinstance(restored.layout_regions, tuple)
    with pytest.raises(FrozenInstanceError):
        restored.page_role = "daily"  # type: ignore[misc]


def test_manifest_rejects_identity_content_and_unknown_fields() -> None:
    payload = template_manifest().to_dict()
    payload["product_name"] = "SEO-mutated identity"

    with pytest.raises(ValueError, match="Unexpected template manifest"):
        TemplateManifest.from_dict(payload)


@pytest.mark.parametrize(
    ("change", "message"),
    (
        ({"density_range": [0.8, 0.5]}, "density_range"),
        ({"supported_formats": []}, "supported_formats"),
        ({"required_content_fields": ["days", "days"]}, "Duplicate"),
        ({"template_id": "Weekly Bad"}, "template_id"),
        ({"semantic_purpose": ""}, "semantic_purpose"),
    ),
)
def test_manifest_rejects_invalid_boundaries(change: dict[str, object], message: str) -> None:
    payload = template_manifest().to_dict()
    payload.update(change)

    with pytest.raises((TypeError, ValueError), match=message):
        TemplateManifest.from_dict(payload)


def test_layout_regions_must_use_declared_content_fields_and_fit_page() -> None:
    payload = template_manifest().to_dict()
    payload["layout_regions"][0]["required_content_fields"] = ["undeclared"]
    with pytest.raises(ValueError, match="undeclared content field"):
        TemplateManifest.from_dict(payload)

    with pytest.raises(ValueError, match="fit within"):
        LayoutRegion(
            region_id="bad",
            semantic_role="bad",
            required_content_fields=("days",),
            optional_content_fields=(),
            bounds=(0.8, 0.2, 0.3, 0.4),
        )


def test_every_required_content_field_must_be_bound_to_a_required_region() -> None:
    payload = template_manifest().to_dict()
    payload["layout_regions"] = [
        region
        for region in payload["layout_regions"]
        if region["region_id"] != "schedule_grid"
    ]

    with pytest.raises(ValueError, match="Required content fields lack layout regions"):
        TemplateManifest.from_dict(payload)


def test_json_objects_cannot_masquerade_as_identifier_arrays() -> None:
    payload = template_manifest().to_dict()
    payload["supported_niches"] = {"student_planning": {"injected": True}}

    with pytest.raises(TypeError, match="supported_niches must be an array"):
        TemplateManifest.from_dict(payload)


@pytest.mark.parametrize(
    "field_name",
    (
        "known_failure_conditions",
        "validated_reference_patterns",
        "compatible_mockups",
        "compatible_campaign_slides",
    ),
)
def test_production_templates_require_autonomous_metadata(field_name: str) -> None:
    payload = template_manifest().to_dict()
    payload[field_name] = []

    with pytest.raises(ValueError, match="Production templates require"):
        TemplateManifest.from_dict(payload)


def test_maturity_contract_distinguishes_autonomous_eligibility() -> None:
    assert TemplateMaturity.PRODUCTION.autonomous_eligible is True
    assert TemplateMaturity.EXPERIMENTAL.autonomous_eligible is False
    assert TemplateMaturity.VALIDATED.autonomous_eligible is False
    assert TemplateMaturity.DEPRECATED.autonomous_eligible is False
