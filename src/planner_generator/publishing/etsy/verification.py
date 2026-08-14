"""Remote Etsy draft comparison and canonical state hashing."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Mapping, Tuple

from planner_generator.artifacts.hashing import canonical_sha256
from planner_generator.release.models import ReleaseCandidate


@dataclass(frozen=True)
class RemoteVerificationReport:
    status: str
    listing_id: int
    remote_state_sha256: str
    mismatches: Tuple[str, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": "1.0",
            "status": self.status,
            "listing_id": self.listing_id,
            "remote_state_sha256": self.remote_state_sha256,
            "mismatches": list(self.mismatches),
        }


def remote_state_sha256(snapshot: Mapping[str, Any]) -> str:
    return canonical_sha256(_normalized_snapshot(snapshot))


def verify_remote_draft(
    candidate: ReleaseCandidate,
    listing_id: int,
    snapshot: Mapping[str, Any],
) -> RemoteVerificationReport:
    normalized = _normalized_snapshot(snapshot)
    listing = candidate.listing
    expected = {
        "listing_id": listing_id,
        "state": "draft",
        "title": listing.title,
        "description": listing.description,
        "tags": list(listing.tags),
        "category": listing.category,
        "attributes": dict(listing.attributes),
        "price": listing.price_recommendation,
        "quantity": listing.quantity,
        "digital_product": True,
        "images": [image.upload_order for image in candidate.listing_images],
        "files": [
            {"name": item.upload_name, "rank": item.upload_order}
            for item in candidate.customer_files
        ],
    }
    mismatches = tuple(
        key for key, expected_value in expected.items() if normalized.get(key) != expected_value
    )
    return RemoteVerificationReport(
        status="MATCH" if not mismatches else "MISMATCH",
        listing_id=listing_id,
        remote_state_sha256=canonical_sha256(normalized),
        mismatches=mismatches,
    )


def _normalized_snapshot(snapshot: Mapping[str, Any]) -> Dict[str, Any]:
    images = snapshot.get("images", [])
    files = snapshot.get("files", [])
    return {
        "listing_id": int(snapshot.get("listing_id", 0)),
        "state": str(snapshot.get("state", "")),
        "title": str(snapshot.get("title", "")),
        "description": str(snapshot.get("description", "")),
        "tags": [str(item) for item in snapshot.get("tags", [])],
        "category": str(snapshot.get("category", "")),
        "attributes": dict(sorted(dict(snapshot.get("attributes", {})).items())),
        "price": str(snapshot.get("price", "")),
        "quantity": int(snapshot.get("quantity", 0)),
        "digital_product": bool(snapshot.get("digital_product", False)),
        "images": [int(item.get("rank", 0)) for item in images],
        "files": [
            {"name": str(item.get("name", "")), "rank": int(item.get("rank", 0))}
            for item in files
        ],
    }
