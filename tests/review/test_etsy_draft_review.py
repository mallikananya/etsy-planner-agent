from __future__ import annotations

from planner_generator.publishing.etsy.operations import OperationJournal
from planner_generator.publishing.etsy.submission import EtsyDraftSubmissionService, SubmissionRetryPolicy
from planner_generator.release.models import ReleaseCandidate
from planner_generator.review.etsy_draft_review import write_etsy_draft_review

from tests.publishing.etsy.helpers import FakeEtsyClient
from tests.release.helpers import release_fixture


def test_compact_etsy_review_page_contains_hash_bound_non_etsy_evidence(tmp_path) -> None:
    artifact_root = tmp_path / "artifacts"
    payload, _ = release_fixture(artifact_root)
    candidate = ReleaseCandidate.from_dict(payload)
    receipt = EtsyDraftSubmissionService(
        client=FakeEtsyClient(candidate),
        journal=OperationJournal(tmp_path / "journal.json"),
        retry_policy=SubmissionRetryPolicy(max_attempts_per_invocation=1, backoff_seconds=(0,)),
    ).submit(candidate, artifact_root)

    path = write_etsy_draft_review(candidate, receipt, tmp_path / "review.html")
    content = path.read_text(encoding="utf-8")

    assert candidate.release_id in content
    assert candidate.release_sha256 in content
    assert str(receipt.listing_id) in content
    assert candidate.claims.claim_evidence_ledger_id in content
    assert candidate.assets.license_report_id in content
    assert "oauth" not in content.lower()
