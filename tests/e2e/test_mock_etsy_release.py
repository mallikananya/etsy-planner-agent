from __future__ import annotations

from planner_generator.publishing.etsy.operations import OperationJournal
from planner_generator.publishing.etsy.publishing import publish_approved
from planner_generator.publishing.etsy.submission import EtsyDraftSubmissionService, SubmissionRetryPolicy
from planner_generator.release.approvals import approve_draft
from planner_generator.release.models import ReleaseCandidate

from tests.publishing.etsy.helpers import FakeEtsyClient
from tests.release.helpers import release_fixture


def test_verified_release_to_explicit_mocked_publication_receipt(tmp_path) -> None:
    artifact_root = tmp_path / "release-artifacts"
    payload, _ = release_fixture(artifact_root)
    candidate = ReleaseCandidate.from_dict(payload)
    client = FakeEtsyClient(candidate)
    draft_receipt = EtsyDraftSubmissionService(
        client=client,
        journal=OperationJournal(tmp_path / "operation-journal.json"),
        retry_policy=SubmissionRetryPolicy(max_attempts_per_invocation=2, backoff_seconds=(0, 0)),
    ).submit(candidate, artifact_root)
    approval = approve_draft(
        candidate,
        draft_receipt,
        operator="e2e-operator@example.test",
        timestamp="2026-08-05T12:00:00Z",
    )

    receipt = publish_approved(
        client,
        candidate,
        draft_receipt,
        approval,
        confirm_live=True,
        journal=OperationJournal(tmp_path / "publication-journal.json"),
    )

    assert draft_receipt.verification_status == "MATCH"
    assert approval.release_sha256 == candidate.release_sha256
    assert receipt.etsy_listing_id == draft_receipt.listing_id
    assert receipt.publication_status == "PUBLISHED"
    assert client.published is True
