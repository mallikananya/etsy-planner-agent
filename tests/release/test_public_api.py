from __future__ import annotations

from planner_generator.publishing.etsy.preflight import run_etsy_preflight
from planner_generator.publishing.etsy.uploads import ordered_customer_files, ordered_listing_images
from planner_generator.release.builder import build_release_candidate
from planner_generator.release.receipts import EtsyDraftReceipt, EtsyPublicationReceipt
from planner_generator.review.approval import approve_draft
from planner_generator.review.revision_requests import request_revision

from .helpers import release_fixture


def test_phase7_public_adapters_preserve_canonical_release_contract(tmp_path) -> None:
    artifact_root = tmp_path / "artifacts"
    payload, _ = release_fixture(artifact_root)
    candidate = build_release_candidate(payload)

    assert run_etsy_preflight(candidate, artifact_root).decision == "PASS"
    assert ordered_listing_images(candidate) == candidate.listing_images
    assert ordered_customer_files(candidate) == candidate.customer_files
    assert EtsyDraftReceipt.__name__ == "EtsyDraftReceipt"
    assert EtsyPublicationReceipt.__name__ == "EtsyPublicationReceipt"
    assert callable(approve_draft)
    assert callable(request_revision)
