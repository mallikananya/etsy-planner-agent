from __future__ import annotations

import pytest
from dataclasses import replace
from inspect import Parameter, signature

from planner_generator.publishing.etsy.operations import OperationJournal
from planner_generator.publishing.etsy.operations import UncertainEtsyWriteError
from planner_generator.publishing.etsy.publishing import (
    LivePublishConfirmationRequired,
    PublicationReconciliationRequired,
    StaleDraftApprovalError,
    publish_approved,
)
from planner_generator.publishing.etsy.submission import EtsyDraftSubmissionService, SubmissionRetryPolicy
from planner_generator.release.approvals import (
    approval_is_current,
    approve_draft,
    reject_draft,
    request_revision,
)
from planner_generator.release.models import ReleaseCandidate

from tests.release.helpers import release_fixture

from .helpers import FakeEtsyClient


def test_public_publish_api_requires_an_operation_journal() -> None:
    assert signature(publish_approved).parameters["journal"].default is Parameter.empty


def _submitted_release(tmp_path):
    artifact_root = tmp_path / "artifacts"
    payload, _ = release_fixture(artifact_root)
    candidate = ReleaseCandidate.from_dict(payload)
    client = FakeEtsyClient(candidate)
    service = EtsyDraftSubmissionService(
        client=client,
        journal=OperationJournal(tmp_path / "operations.json"),
        retry_policy=SubmissionRetryPolicy(max_attempts_per_invocation=1, backoff_seconds=(0,)),
    )
    receipt = service.submit(candidate, artifact_root)
    return candidate, client, receipt


def test_approval_is_tied_to_exact_local_release_and_remote_draft_hash(tmp_path) -> None:
    candidate, _, receipt = _submitted_release(tmp_path)
    approval = approve_draft(
        candidate,
        receipt,
        operator="operator@example.test",
        timestamp="2026-08-05T12:00:00Z",
    )

    assert approval_is_current(
        approval,
        candidate,
        remote_state_sha256=receipt.verified_remote_state_sha256,
    )
    assert not approval_is_current(approval, candidate, remote_state_sha256="f" * 64)
    changed = candidate.to_dict()
    changed["listing"]["description"] += " Changed after approval."
    assert not approval_is_current(
        approval,
        ReleaseCandidate.from_dict(changed),
        remote_state_sha256=receipt.verified_remote_state_sha256,
    )


def test_live_publish_requires_confirmation_and_current_remote_state(tmp_path) -> None:
    candidate, client, receipt = _submitted_release(tmp_path)
    approval = approve_draft(
        candidate,
        receipt,
        operator="operator@example.test",
        timestamp="2026-08-05T12:00:00Z",
    )

    publication_journal = OperationJournal(tmp_path / "publication-operations.json")
    with pytest.raises(LivePublishConfirmationRequired, match="confirm-live"):
        publish_approved(
            client,
            candidate,
            receipt,
            approval,
            confirm_live=False,
            journal=publication_journal,
        )
    assert client.calls["publish_listing"] == 0

    changed = dict(client.fetch_draft(1001))
    changed["title"] = "Remote title changed after approval"
    client.remote_override = changed
    with pytest.raises(StaleDraftApprovalError, match="changed after approval"):
        publish_approved(
            client,
            candidate,
            receipt,
            approval,
            confirm_live=True,
            journal=publication_journal,
        )
    assert client.calls["publish_listing"] == 0

    client.remote_override = None
    publication = publish_approved(
        client,
        candidate,
        receipt,
        approval,
        confirm_live=True,
        journal=publication_journal,
    )
    repeated = publish_approved(
        client,
        candidate,
        receipt,
        approval,
        confirm_live=True,
        journal=publication_journal,
    )
    assert publication.etsy_listing_id == 1001
    assert publication.release_sha256 == candidate.release_sha256
    assert publication.etsy_listing_url == "https://www.etsy.com/listing/1001"
    assert repeated.receipt_sha256 == publication.receipt_sha256
    assert client.calls["publish_listing"] == 1


def test_publish_blocks_tampered_listing_approval_and_journals_uncertain_activation(tmp_path) -> None:
    candidate, client, receipt = _submitted_release(tmp_path)
    approval = approve_draft(
        candidate,
        receipt,
        operator="operator@example.test",
        timestamp="2026-08-05T12:00:00Z",
    )
    with pytest.raises(StaleDraftApprovalError, match="listing"):
        publish_approved(
            client,
            candidate,
            receipt,
            replace(approval, etsy_listing_id=9999),
            confirm_live=True,
            journal=OperationJournal(tmp_path / "tampered-publication.json"),
        )

    class UncertainPublishClient(FakeEtsyClient):
        def publish_listing(self, listing_id):
            self.calls["publish_listing"] += 1
            raise UncertainEtsyWriteError("connection closed after activation")

    uncertain_client = UncertainPublishClient(candidate)
    journal = OperationJournal(tmp_path / "publication-uncertain.json")
    with pytest.raises(PublicationReconciliationRequired, match="reconcile"):
        publish_approved(
            uncertain_client,
            candidate,
            receipt,
            approval,
            confirm_live=True,
            journal=journal,
        )
    assert journal.events[-1].status == "BLOCKED"
    with pytest.raises(PublicationReconciliationRequired, match="reconciliation"):
        publish_approved(
            uncertain_client,
            candidate,
            receipt,
            approval,
            confirm_live=True,
            journal=journal,
        )
    assert uncertain_client.calls["publish_listing"] == 1


def test_reject_and_request_revision_records_are_immutable_and_explicit(tmp_path) -> None:
    candidate, _, receipt = _submitted_release(tmp_path)

    rejected = reject_draft(
        candidate,
        receipt,
        operator="operator@example.test",
        reason="customer package needs correction",
        timestamp="2026-08-05T12:00:00Z",
    )
    revision = request_revision(
        candidate,
        receipt,
        operator="operator@example.test",
        reason="replace the dense-page campaign proof",
        timestamp="2026-08-05T12:01:00Z",
    )

    assert rejected.decision == "REJECT"
    assert rejected.release_status == "QUARANTINED"
    assert revision.decision == "REQUEST_REVISION"
    assert revision.next_product_revision == candidate.product_revision + 1
