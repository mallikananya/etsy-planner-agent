from __future__ import annotations

from pathlib import Path
from typing import Mapping, Sequence

from planner_generator.planner_specs.models import BundleSpec, PageSpec, SectionSpec
from planner_generator.product_specification.models import (
    CURRENT_SCHEMA_VERSION,
    AssetInput,
    CanonicalPage,
    CanonicalSection,
    InventoryEntry,
    OutputFormat,
    ProductIdentity,
    ProductSpecification,
    SpecPurpose,
)
from planner_generator.theme_engine.models import Theme


def _canonical_section(section: SectionSpec) -> CanonicalSection:
    return CanonicalSection(
        section_id=section.id,
        section_type=section.type,
        title=section.title,
        fields=section.fields,
    )


def _canonical_page(page: PageSpec) -> CanonicalPage:
    return CanonicalPage(
        page_id=page.id,
        page_type=page.page_type,
        title=page.title,
        subtitle=page.subtitle,
        sections=tuple(_canonical_section(section) for section in page.sections),
        metadata=page.metadata,
    )


def _resolve_page(reference: str, pages: Mapping[str, PageSpec]) -> PageSpec:
    direct = pages.get(reference)
    if direct is not None:
        return direct
    stem = Path(reference).stem
    matches = [page for key, page in pages.items() if Path(key).stem == stem or page.id == stem]
    unique_matches = {id(page): page for page in matches}
    if len(unique_matches) != 1:
        raise ValueError("Legacy page reference '{}' must resolve to exactly one supplied page.".format(reference))
    return next(iter(unique_matches.values()))


def adapt_legacy_bundle_theme(
    bundle: BundleSpec,
    theme: Theme,
    pages: Mapping[str, PageSpec],
    *,
    accepted_identity: ProductIdentity,
    revision: str,
    purpose: SpecPurpose = SpecPurpose.PRODUCTION,
    assets: Sequence[AssetInput] = (),
) -> ProductSpecification:
    """Purely adapt legacy objects after a caller explicitly accepts their identity.

    The accepted product name must be the bundle's actual name. Legacy SEO and
    opportunity metadata are intentionally never consulted for product identity.
    """

    if accepted_identity.product_name != bundle.name:
        raise ValueError("accepted_identity.product_name must exactly match legacy bundle name.")
    inventory = tuple(
        InventoryEntry(
            page=_canonical_page(_resolve_page(reference.page, pages)),
            repeat=reference.repeat * bundle.sequence_repeat,
        )
        for reference in bundle.pages
    )
    actual_page_count = sum(item.repeat for item in inventory)
    legacy_page_count = bundle.metadata.get("page_count")
    if legacy_page_count is not None:
        try:
            declared_legacy_count = int(legacy_page_count)
        except (TypeError, ValueError) as error:
            raise ValueError("legacy page_count must be an integer.") from error
        if declared_legacy_count != actual_page_count:
            raise ValueError(
                "legacy page_count {} contradicts expanded inventory page count {}.".format(
                    declared_legacy_count, actual_page_count
                )
            )
    normalized_sizes = sorted(
        (("us-letter" if size.lower() == "letter" else size.lower()), size.lower())
        for size in bundle.paper_sizes
    )
    formats = tuple(
        OutputFormat(
            format_id=format_id,
            media_type="application/pdf",
            page_size_id=page_size_id,
        )
        for format_id, page_size_id in normalized_sizes
    )
    canonical_theme = {
        "theme_id": theme.id,
        "name": theme.name,
        "colors": theme.colors,
        "typography": theme.typography,
        "spacing": theme.spacing,
        "strokes": theme.strokes,
    }
    return ProductSpecification(
        schema_version=CURRENT_SCHEMA_VERSION,
        revision=revision,
        purpose=purpose,
        identity=accepted_identity,
        declared_page_count=actual_page_count,
        formats=formats,
        inventory=inventory,
        theme=canonical_theme,
        capabilities=("pdf_export",),
        navigation=(),
        requested_claim_ids=("printable",),
        assets=tuple(assets),
    )


def adapt_legacy_bundle(
    bundle_path: str | Path,
    theme_path: str | Path,
    *,
    revision: str,
    accepted_identity: ProductIdentity | None = None,
    purpose: SpecPurpose = SpecPurpose.PRODUCTION,
) -> ProductSpecification:
    """Load useful legacy bundle/theme files into canonical truth without rendering.

    The legacy bundle's explicit ``name`` is the only default accepted name;
    SEO and market metadata are never considered. Callers may provide an
    explicit identity, which must still match that accepted bundle name.
    """

    from planner_generator.planner_specs.loader import load_bundle_spec, load_page_spec
    from planner_generator.theme_engine.loader import load_theme

    resolved_bundle_path = Path(bundle_path)
    bundle = load_bundle_spec(resolved_bundle_path)
    theme = load_theme(theme_path)
    pages = {}
    for reference in bundle.pages:
        page_path = Path(reference.page)
        if not page_path.is_absolute():
            page_path = resolved_bundle_path.parent / page_path
        pages[reference.page] = load_page_spec(page_path)
    identity = accepted_identity or ProductIdentity(
        product_id=bundle.id.replace("_", "-"),
        product_name=bundle.name,
        brand_name=str(bundle.metadata.get("brand_name") or theme.name),
    )
    return adapt_legacy_bundle_theme(
        bundle,
        theme,
        pages,
        accepted_identity=identity,
        revision=revision,
        purpose=purpose,
    )


__all__ = ["adapt_legacy_bundle", "adapt_legacy_bundle_theme"]
