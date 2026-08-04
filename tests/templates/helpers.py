from __future__ import annotations

from dataclasses import replace

from planner_generator.templates.models import (
    LayoutRegion,
    TemplateManifest,
    TemplateMaturity,
)


ALL_FORMATS = (
    "us_letter_print",
    "a4_print",
    "tablet_4_3",
    "low_ink",
)


def template_manifest(
    template_id: str = "weekly_academic_schedule.v1",
    *,
    page_role: str = "weekly_schedule",
    family: str = "dated_navigable_planner",
    niche: str = "student_planning",
    design_profile: str = "academic_editorial.v1",
    maturity: TemplateMaturity = TemplateMaturity.PRODUCTION,
) -> TemplateManifest:
    manifest = TemplateManifest(
        schema_version="1.0",
        template_id=template_id,
        template_type="page_family",
        page_role=page_role,
        semantic_purpose="Expose commitments, priorities, and schedule blocks for one week.",
        composition_variant=(
            "guided_canvas" if family == "guided_workbook" else "academic_schedule"
        ),
        maturity=maturity,
        supported_product_families=(family,),
        supported_niches=(niche,),
        supported_formats=ALL_FORMATS,
        required_content_fields=("week_label", "days", "priorities", "schedule_blocks"),
        optional_content_fields=("notes",),
        layout_regions=(
            LayoutRegion(
                region_id="week_header",
                semantic_role="week_identity_band",
                required_content_fields=("week_label",),
                optional_content_fields=(),
                bounds=(0.04, 0.05, 0.92, 0.08),
            ),
            LayoutRegion(
                region_id="schedule_grid",
                semantic_role="time_grid",
                required_content_fields=("days", "schedule_blocks"),
                optional_content_fields=(),
                bounds=(0.04, 0.16, 0.70, 0.78),
            ),
            LayoutRegion(
                region_id="priority_rail",
                semantic_role="priority_sidebar",
                required_content_fields=("priorities",),
                optional_content_fields=("notes",),
                bounds=(0.76, 0.16, 0.20, 0.78),
            ),
        ),
        typographic_roles=("page_title", "section_label", "body", "annotation"),
        density_range=(0.55, 0.78),
        required_asset_ids=(),
        allowed_asset_purposes=("icon", "ornament", "texture"),
        navigation_anchors=("week_label", "day_column"),
        known_failure_conditions=(
            "more_than_eight_schedule_blocks",
            "section_label_longer_than_24_characters",
        ),
        qa_policy_id="weekly_academic.v1",
        validated_reference_patterns=("structured_medium_density",),
        compatible_design_profiles=(design_profile,),
        compatible_mockups=("tablet_hero", "page_cascade", "navigation_demonstration"),
        compatible_campaign_slides=(
            "hero",
            "page_category_overview",
            "feature_proof",
            "compatibility",
            "included_files",
        ),
    )
    return replace(manifest)
