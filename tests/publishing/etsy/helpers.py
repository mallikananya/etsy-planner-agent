from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any, Dict, Mapping

from planner_generator.release.models import ReleaseCandidate


class FakeEtsyClient:
    def __init__(self, candidate: ReleaseCandidate, *, fail_image_order_once: int | None = None) -> None:
        self.candidate = candidate
        self.fail_image_order_once = fail_image_order_once
        self.failed = False
        self.calls: Counter[str] = Counter()
        self.image_calls: Counter[int] = Counter()
        self.file_calls: Counter[int] = Counter()
        self.published = False
        self.remote_override: Dict[str, Any] | None = None

    def create_draft(self, payload: Mapping[str, Any], *, idempotency_key: str) -> Mapping[str, Any]:
        self.calls["create_draft"] += 1
        assert idempotency_key
        assert payload["title"] == self.candidate.listing.title
        return {"listing_id": 1001, "state": "draft"}

    def upload_listing_image(
        self,
        listing_id: int,
        path: Path,
        *,
        upload_order: int,
        artifact_hash: str,
    ) -> Mapping[str, Any]:
        from planner_generator.publishing.etsy.operations import RetryableEtsyError

        self.calls["upload_listing_image"] += 1
        self.image_calls[upload_order] += 1
        assert listing_id == 1001
        assert path.is_file()
        assert artifact_hash
        if upload_order == self.fail_image_order_once and not self.failed:
            self.failed = True
            raise RetryableEtsyError("temporary Etsy image failure")
        return {"listing_image_id": 2000 + upload_order, "rank": upload_order}

    def upload_listing_file(
        self,
        listing_id: int,
        path: Path,
        *,
        upload_name: str,
        upload_order: int,
        artifact_hash: str,
    ) -> Mapping[str, Any]:
        self.calls["upload_listing_file"] += 1
        self.file_calls[upload_order] += 1
        assert listing_id == 1001
        assert path.is_file()
        assert upload_name == "Academic Student Planner.zip"
        assert artifact_hash
        return {"listing_file_id": 3000 + upload_order, "name": upload_name}

    def fetch_draft(self, listing_id: int) -> Mapping[str, Any]:
        self.calls["fetch_draft"] += 1
        assert listing_id == 1001
        if self.remote_override is not None:
            return self.remote_override
        listing = self.candidate.listing
        return {
            "listing_id": 1001,
            "state": "draft",
            "title": listing.title,
            "description": listing.description,
            "tags": list(listing.tags),
            "category": listing.category,
            "attributes": dict(listing.attributes),
            "price": listing.price_recommendation,
            "quantity": listing.quantity,
            "digital_product": listing.digital_product,
            "images": [
                {"listing_image_id": 2000 + image.upload_order, "rank": image.upload_order}
                for image in self.candidate.listing_images
            ],
            "files": [
                {
                    "listing_file_id": 3000 + item.upload_order,
                    "name": item.upload_name,
                    "rank": item.upload_order,
                }
                for item in self.candidate.customer_files
            ],
        }

    def publish_listing(self, listing_id: int) -> Mapping[str, Any]:
        self.calls["publish_listing"] += 1
        assert listing_id == 1001
        self.published = True
        return {"listing_id": listing_id, "state": "active", "url": "https://www.etsy.com/listing/1001"}
