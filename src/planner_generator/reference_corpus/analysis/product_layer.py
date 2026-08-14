"""Bounded, deterministic extraction of product-level observations."""

from __future__ import annotations

from typing import List, Tuple

from ..models import ProductObservation, SourceKind


def analyze_product_layer(text: str, source_kind: SourceKind) -> ProductObservation:
    """Extract conservative product facts without campaign presentation details."""

    normalized = " ".join(text.lower().split())
    if source_kind is SourceKind.VISUAL_REFERENCE:
        return ProductObservation(
            modality="visual_reference",
            architecture="reference_composition",
        )

    if "planner" in normalized:
        modality = "digital_planner"
        architecture = "multi_section_planner"
    elif "workbook" in normalized:
        modality = "printable_workbook"
        architecture = "guided_workbook"
    else:
        modality = "public_product"
        architecture = "documented_product_system"

    families = _present_terms(
        normalized,
        ("daily", "weekly", "reflection", "notes", "prompts", "exercises", "check-ins", "recap"),
    )
    navigation: List[str] = []
    if "tabbed navigation" in normalized or "tabbed" in normalized:
        navigation.append("tabbed navigation")
    if "section sequence" in normalized or "chapter" in normalized:
        navigation.append("section sequence")

    formats: List[str] = []
    if "pdf" in normalized:
        formats.append("PDF")
    if "a4" in normalized:
        formats.append("A4")
    if "letter" in normalized:
        formats.append("Letter")

    functional = ()
    if "inside-page" in normalized or "page overview" in normalized:
        functional = ("representative inside-page evidence",)
    compatibility = ()
    if formats:
        compatibility = ("explicit format compatibility",)

    breadth = ()
    if families:
        breadth = ("{} page families".format(len(families)),)
    return ProductObservation(
        modality=modality,
        architecture=architecture,
        page_families=families,
        navigation=tuple(navigation),
        formats=tuple(formats),
        breadth=breadth,
        functional_proof=functional,
        compatibility_proof=compatibility,
    )


def _present_terms(text: str, candidates: Tuple[str, ...]) -> Tuple[str, ...]:
    return tuple(candidate for candidate in candidates if candidate in text)
