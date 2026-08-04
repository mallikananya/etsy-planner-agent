from __future__ import annotations

from pathlib import Path
from typing import Iterable, Mapping

from planner_generator.content_profiles.registry import load_content_profile_registry
from planner_generator.content_profiles.resolution import resolve_content_profile
from planner_generator.product_families.registry import load_product_family_registry
from planner_generator.product_specification.models import (
    CanonicalPage,
    CanonicalSection,
    DesignIntent,
    InventoryEntry,
    NavigationLink,
    OutputFormat,
    ProductIdentity,
    ProductSpecification,
    SpecPurpose,
)
from planner_generator.templates.registry import load_template_registry


ROOT = Path(__file__).resolve().parents[2]
ALL_ADAPTER_IDS = (
    "us_letter_print.v1",
    "a4_print.v1",
    "tablet_4_3.v1",
    "low_ink.v1",
)
FORMAT_PAGE_SIZES = {
    "us_letter_print": "letter",
    "a4_print": "a4",
    "tablet_4_3": "tablet_4_3",
    "low_ink": "letter",
}
FAMILY_CASES = (
    (
        "dated_navigable_planner",
        "student_planning",
        "academic_editorial.v1",
    ),
    (
        "guided_workbook",
        "small_business_branding",
        "modern_business.v1",
    ),
    (
        "tracker_and_log",
        "home_management",
        "warm_home_management.v1",
    ),
)


def build_specification(
    family_id: str,
    niche_id: str,
    design_profile_id: str,
    *,
    product_name: str | None = None,
    autonomous: bool = True,
    adapter_ids: tuple[str, ...] = ALL_ADAPTER_IDS,
    roles: Iterable[str] | None = None,
    content_overrides: Mapping[str, Mapping[str, object]] | None = None,
) -> ProductSpecification:
    family_registry = load_product_family_registry(ROOT / "specs" / "product_families")
    profile_registry = load_content_profile_registry(ROOT / "specs" / "content_profiles")
    family = family_registry.require(family_id)
    profile = profile_registry.require(niche_id)
    requirements = resolve_content_profile(family, profile)
    selected_roles = tuple(roles or requirements.required_page_roles)
    template_registry = load_template_registry(ROOT / "templates")
    inventory = []
    for index, role in enumerate(selected_roles, start=1):
        matching = tuple(
            manifest
            for manifest in template_registry.for_page_role(role)
            if family_id in manifest.supported_product_families
            and niche_id in manifest.supported_niches
            and design_profile_id in manifest.compatible_design_profiles
        )
        fields = sorted(
            {
                field_name
                for manifest in matching
                for field_name in (
                    manifest.required_content_fields
                    + manifest.optional_content_fields
                )
            }
        )
        content = {
            field_name: field_name.replace("_", " ").title()
            for field_name in fields
        }
        content.update((content_overrides or {}).get(role, {}))
        if role == "monthly_calendar":
            content.setdefault("year", 2026)
        if role == "weekly_schedule":
            content.setdefault("week_start", "monday")
        inventory.append(
            InventoryEntry(
                page=CanonicalPage(
                    page_id="page-{:02d}-{}".format(index, role),
                    page_type="semantic_page",
                    title=role.replace("_", " ").title(),
                    sections=(
                        CanonicalSection(
                            section_id="content",
                            section_type="semantic_content",
                            title="Content",
                            fields={"content": content},
                        ),
                    ),
                    metadata={"page_role": role, "content": content},
                )
            )
        )
    base_format_ids = tuple(_base_adapter_id(item) for item in adapter_ids)
    formats = tuple(
        OutputFormat(
            format_id=format_id,
            media_type="application/pdf",
            page_size_id=FORMAT_PAGE_SIZES[format_id],
        )
        for format_id in base_format_ids
    )
    navigation_required = family.navigation_expectation.value == "required"
    navigation = (
        (
            NavigationLink(
                source_page_id=inventory[1].page.page_id,
                target_page_id=inventory[2].page.page_id,
                bounds=(0.05, 0.05, 0.2, 0.08),
                label="Open first planning page",
            ),
        )
        if navigation_required and len(inventory) >= 3
        else ()
    )
    capabilities = ("pdf_export", "printable_pdf") + (
        ("internal_navigation",) if navigation_required else ()
    )
    return ProductSpecification(
        schema_version="1.0.0",
        revision="r1",
        purpose=SpecPurpose.TEST,
        identity=ProductIdentity(
            product_id="{}-sample".format(family_id.replace("_", "-")),
            product_name=product_name or "{} Sample".format(niche_id.replace("_", " ").title()),
            brand_name="Atelier Aurelia",
        ),
        declared_page_count=len(inventory),
        formats=formats,
        inventory=tuple(inventory),
        theme={},
        capabilities=capabilities,
        navigation=navigation,
        design_intent=DesignIntent(
            product_family_id=family_id,
            niche_profile_id=niche_id,
            preferred_design_profile_ids=(design_profile_id,),
            format_adapter_ids=adapter_ids,
            autonomous=autonomous,
        ),
    )


def _base_adapter_id(adapter_id: str) -> str:
    return adapter_id.rsplit(".v", 1)[0]
