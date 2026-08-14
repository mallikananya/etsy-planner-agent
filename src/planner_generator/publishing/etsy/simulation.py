"""Deterministic in-memory Etsy draft used only for local verification."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Mapping

from planner_generator.release.models import ReleaseCandidate


class SimulatedEtsyClient:
    def __init__(self, candidate: ReleaseCandidate) -> None:
        self.candidate = candidate
        self.listing_id = int(candidate.release_sha256[:12], 16) % 900_000_000 + 100_000_000
        self.images: Dict[int, int] = {}
        self.files: Dict[int, str] = {}
        self.created = False

    def create_draft(self, payload: Mapping[str, Any], *, idempotency_key: str) -> Mapping[str, Any]:
        if not idempotency_key or payload.get("state") != "draft":
            raise ValueError("Simulation accepts only an idempotent draft request.")
        self.created = True
        return {"listing_id": self.listing_id, "state": "draft"}

    def upload_listing_image(
        self,
        listing_id: int,
        path: Path,
        *,
        upload_order: int,
        artifact_hash: str,
    ) -> Mapping[str, Any]:
        self._require_listing(listing_id)
        if not path.is_file() or not artifact_hash:
            raise ValueError("Simulation image input is invalid.")
        remote_id = self.listing_id * 100 + upload_order
        self.images[upload_order] = remote_id
        return {"listing_image_id": remote_id, "rank": upload_order}

    def upload_listing_file(
        self,
        listing_id: int,
        path: Path,
        *,
        upload_name: str,
        upload_order: int,
        artifact_hash: str,
    ) -> Mapping[str, Any]:
        self._require_listing(listing_id)
        if not path.is_file() or not artifact_hash:
            raise ValueError("Simulation customer-file input is invalid.")
        self.files[upload_order] = upload_name
        return {"listing_file_id": self.listing_id * 1000 + upload_order, "name": upload_name}

    def fetch_draft(self, listing_id: int) -> Mapping[str, Any]:
        self._require_listing(listing_id)
        listing = self.candidate.listing
        return {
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
            "images": [
                {"listing_image_id": self.images[order], "rank": order}
                for order in sorted(self.images)
            ],
            "files": [
                {"listing_file_id": self.listing_id * 1000 + order, "name": self.files[order], "rank": order}
                for order in sorted(self.files)
            ],
        }

    def publish_listing(self, listing_id: int) -> Mapping[str, Any]:
        raise PermissionError("Local Etsy simulation cannot publish a listing.")

    def _require_listing(self, listing_id: int) -> None:
        if not self.created or listing_id != self.listing_id:
            raise ValueError("Unknown simulated Etsy draft.")
