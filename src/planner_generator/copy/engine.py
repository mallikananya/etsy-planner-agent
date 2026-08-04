from __future__ import annotations

import re
from types import MappingProxyType
from typing import Iterable, List, Tuple

from planner_generator.campaign.models import VerifiedProductManifest

from .models import ListingCopy


ETSY_TITLE_LIMIT = 140
ETSY_TAG_LIMIT = 20
_INTERNAL_TERMS = ("phase 5", "verified manifest", "fixture", "schema_version", "artifact_sha256")


def generate_listing_copy(manifest: VerifiedProductManifest) -> ListingCopy:
    format_summary = _format_summary(manifest.formats)
    title_suffix = f" | {format_summary}" if format_summary else ""
    title = f"{manifest.product_name}{title_suffix}"
    if len(title) > ETSY_TITLE_LIMIT:
        title = manifest.product_name[:ETSY_TITLE_LIMIT].rstrip()
    features = tuple(claim.text for claim in manifest.claims)
    included = tuple(
        f"{page.page_role.replace('_', ' ').title()} · {page.format_id.replace('_', ' ')}"
        for page in manifest.pages
    )
    compatibility = _compatibility(manifest)
    description = _description(manifest, features, included, compatibility)
    if any(term in description.lower() for term in _INTERNAL_TERMS):
        raise ValueError("Listing copy contains internal development language.")
    tags = _tags(manifest)
    price_cents = 500 + len(manifest.pages) * 35 + max(0, len(manifest.formats) - 1) * 125
    return ListingCopy(
        product_name=manifest.product_name,
        title=title,
        description=description,
        tags=tags,
        feature_copy=features,
        included_files=included,
        compatibility_statements=compatibility,
        download_instructions=(
            "Complete checkout, then download the files from your Etsy Purchases page.",
            "Open the edition that matches your intended print or tablet workflow.",
        ),
        digital_product_disclaimer="Digital product only; no physical item will be shipped.",
        personal_use_terms="For personal use only. Do not resell, share, or redistribute the files.",
        claim_ids=tuple(claim.claim_id for claim in manifest.claims),
        category="Paper & Party Supplies > Paper > Calendars & Planners",
        attributes=MappingProxyType({"delivery": "digital", "made_by": "seller"}),
        price_cents=price_cents,
        price_currency="USD",
        pricing_rationale="Versioned local pricing policy based on verified page and format counts; not a live market quote.",
    )


def _description(
    manifest: VerifiedProductManifest,
    features: Tuple[str, ...],
    included: Tuple[str, ...],
    compatibility: Tuple[str, ...],
) -> str:
    return "\n\n".join(
        (
            manifest.product_name,
            f"Created for {manifest.buyer.audience}, this planner helps you {manifest.buyer.primary_outcome}.",
            "Verified features:\n" + "\n".join(f"• {item}" for item in features),
            "Included files:\n" + "\n".join(f"• {item}" for item in included),
            "Compatibility:\n" + "\n".join(f"• {item}" for item in compatibility),
            "How to download:\n• Complete checkout.\n• Download from your Etsy Purchases page.",
            "Digital product only; no physical item will be shipped.",
            "For personal use only. Do not resell, share, or redistribute the files.",
        )
    )


def _format_summary(formats: Iterable[str]) -> str:
    values = tuple(formats)
    has_print = any("print" in value for value in values)
    has_tablet = any("tablet" in value for value in values)
    if has_print and has_tablet:
        return "Print + Tablet Planner"
    if has_tablet:
        return "Tablet Planner"
    if has_print:
        return "Printable Planner"
    return ""


def _compatibility(manifest: VerifiedProductManifest) -> Tuple[str, ...]:
    statements: List[str] = []
    if any("print" in value for value in manifest.formats):
        statements.append("Includes a print-formatted edition.")
    if any("tablet" in value for value in manifest.formats):
        statements.append("Includes a tablet-formatted edition.")
    if "internal_navigation" in manifest.capabilities:
        statements.append("The verified tablet edition includes internal navigation.")
    return tuple(statements)


def _tags(manifest: VerifiedProductManifest) -> Tuple[str, ...]:
    raw = [
        *manifest.buyer.niche_terms,
        *(page.page_role.replace("_", " ") for page in manifest.pages),
        "academic planner",
        "student organizer",
        "deadline tracker",
        "study schedule",
        "digital planner",
        "printable planner",
        "tablet planner",
        "linked planner" if "internal_navigation" in manifest.capabilities else "planning pages",
        "weekly organizer",
        "school planner",
        "college planner",
        "assignment planner",
        "planner download",
        "study planner",
    ]
    normalized = []
    for value in raw:
        tag = re.sub(r"\s+", " ", value.strip().lower())[:ETSY_TAG_LIMIT].rstrip()
        if tag and tag not in normalized:
            normalized.append(tag)
        if len(normalized) == 13:
            break
    if len(normalized) != 13:
        raise ValueError("Unable to derive exactly 13 truthful unique tags.")
    return tuple(normalized)
