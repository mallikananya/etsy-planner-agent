from __future__ import annotations

import pytest

from planner_generator.publishing.etsy.operations import (
    BlockedSubmissionError,
    OperationJournal,
    RetryableSubmissionError,
    UncertainEtsyWriteError,
)
from planner_generator.publishing.etsy.submission import EtsyDraftSubmissionService, SubmissionRetryPolicy
from planner_generator.release.models import ReleaseCandidate

from tests.release.helpers import release_fixture

from .helpers import FakeEtsyClient


def test_draft_submission_is_idempotent_and_resumes_only_missing_operations(tmp_path) -> None:
    artifact_root = tmp_path / "artifacts"
    payload, _ = release_fixture(artifact_root)
    candidate = ReleaseCandidate.from_dict(payload)
    client = FakeEtsyClient(candidate, fail_image_order_once=2)
    journal = OperationJournal(tmp_path / "etsy-operations.json")
    service = EtsyDraftSubmissionService(
        client=client,
        journal=journal,
        retry_policy=SubmissionRetryPolicy(max_attempts_per_invocation=1, backoff_seconds=(0,)),
    )

    with pytest.raises(RetryableSubmissionError, match="temporary Etsy image failure"):
        service.submit(candidate, artifact_root)

    receipt = service.submit(candidate, artifact_root)
    repeated = service.submit(candidate, artifact_root)

    assert receipt.listing_id == 1001
    assert receipt.release_sha256 == candidate.release_sha256
    assert receipt.verification_status == "MATCH"
    assert repeated.receipt_sha256 == receipt.receipt_sha256
    assert client.calls["create_draft"] == 1
    assert client.image_calls == {1: 1, 2: 2}
    assert client.file_calls == {1: 1}
    assert all(operation.status == "SUCCEEDED" for operation in journal.operations_for(candidate.release_id))


def test_same_release_hash_uses_same_idempotency_key_but_modified_release_does_not(tmp_path) -> None:
    artifact_root = tmp_path / "artifacts"
    payload, _ = release_fixture(artifact_root)
    candidate = ReleaseCandidate.from_dict(payload)

    from planner_generator.publishing.etsy.idempotency import release_idempotency_key

    first = release_idempotency_key(candidate)
    assert first == release_idempotency_key(ReleaseCandidate.from_dict(candidate.to_dict()))
    changed = candidate.to_dict()
    changed["listing"]["description"] += " Includes a concise download guide."
    assert release_idempotency_key(ReleaseCandidate.from_dict(changed)) != first


def test_uncertain_create_response_is_not_blindly_retried(tmp_path) -> None:
    artifact_root = tmp_path / "artifacts"
    payload, _ = release_fixture(artifact_root)
    candidate = ReleaseCandidate.from_dict(payload)

    class UncertainCreateClient(FakeEtsyClient):
        def create_draft(self, payload, *, idempotency_key):
            self.calls["create_draft"] += 1
            raise UncertainEtsyWriteError("connection closed after request transmission")

    client = UncertainCreateClient(candidate)
    service = EtsyDraftSubmissionService(
        client=client,
        journal=OperationJournal(tmp_path / "operations.json"),
        retry_policy=SubmissionRetryPolicy(max_attempts_per_invocation=3, backoff_seconds=(0, 0, 0)),
    )

    with pytest.raises(BlockedSubmissionError, match="Non-retryable"):
        service.submit(candidate, artifact_root)
    with pytest.raises(BlockedSubmissionError, match="blocked operation"):
        service.submit(candidate, artifact_root)
    assert client.calls["create_draft"] == 1
