"""Etsy request payloads derived only from immutable release truth."""

from __future__ import annotations

from typing import Any, Dict

from planner_generator.release.models import ReleaseCandidate


def create_draft_payload(candidate: ReleaseCandidate) -> Dict[str, Any]:
    listing = candidate.listing
    return {
        "title": listing.title,
        "description": listing.description,
        "tags": list(listing.tags),
        "category": listing.category,
        "attributes": dict(listing.attributes),
        "price": listing.price_recommendation,
        "quantity": listing.quantity,
        "digital_product": True,
        "type": "download",
        "who_made": "i_did",
        "when_made": "made_to_order",
        "state": "draft",
    }
