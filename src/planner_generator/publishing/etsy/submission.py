"""Resumable Etsy draft submission from one exact ReleaseCandidate."""

from __future__ import annotations

import time
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Protocol, Tuple

from planner_generator.artifacts.hashing import canonical_sha256
from planner_generator.publishing.etsy.idempotency import operation_id, release_idempotency_key
from planner_generator.publishing.etsy.operations import (
    BlockedSubmissionError,
    OperationJournal,
    RetryableEtsyError,
    RetryableSubmissionError,
)
from planner_generator.publishing.etsy.payload import create_draft_payload
from planner_generator.publishing.etsy.verification import verify_remote_draft
from planner_generator.release.models import ReleaseCandidate
from planner_generator.release.validation import validate_release_candidate


class EtsyReleaseClient(Protocol):
    def create_draft(self, payload: Mapping[str, Any], *, idempotency_key: str) -> Mapping[str, Any]: ...

    def upload_listing_image(
        self,
        listing_id: int,
        path: Path,
        *,
        upload_order: int,
        artifact_hash: str,
    ) -> Mapping[str, Any]: ...

    def upload_listing_file(
        self,
        listing_id: int,
        path: Path,
        *,
        upload_name: str,
        upload_order: int,
        artifact_hash: str,
    ) -> Mapping[str, Any]: ...

    def fetch_draft(self, listing_id: int) -> Mapping[str, Any]: ...

    def publish_listing(self, listing_id: int) -> Mapping[str, Any]: ...


@dataclass(frozen=True)
class SubmissionRetryPolicy:
    max_attempts_per_invocation: int = 3
    backoff_seconds: Tuple[float, ...] = (0.5, 1.0, 2.0)

    def __post_init__(self) -> None:
        if (
            isinstance(self.max_attempts_per_invocation, bool)
            or not isinstance(self.max_attempts_per_invocation, int)
            or not 1 <= self.max_attempts_per_invocation <= 10
        ):
            raise ValueError("max_attempts_per_invocation must be from 1 through 10.")
        delays = tuple(float(item) for item in self.backoff_seconds)
        if not delays or any(item < 0 or item > 300 for item in delays):
            raise ValueError("backoff_seconds must contain bounded non-negative delays.")
        object.__setattr__(self, "backoff_seconds", delays)

    def delay_for(self, failed_attempt_index: int) -> float:
        return self.backoff_seconds[min(failed_attempt_index, len(self.backoff_seconds) - 1)]


@dataclass(frozen=True)
class EtsyDraftReceipt:
    release_id: str
    release_sha256: str
    listing_id: int
    idempotency_key: str
    verification_status: str
    verified_remote_state_sha256: str
    operation_ids: Tuple[str, ...]
    draft_created_at: str
    publication_performed: bool = False

    @property
    def receipt_sha256(self) -> str:
        return canonical_sha256(self.to_dict())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": "1.0",
            "release_id": self.release_id,
            "release_sha256": self.release_sha256,
            "listing_id": self.listing_id,
            "idempotency_key": self.idempotency_key,
            "verification_status": self.verification_status,
            "verified_remote_state_sha256": self.verified_remote_state_sha256,
            "operation_ids": list(self.operation_ids),
            "draft_created_at": self.draft_created_at,
            "publication_performed": self.publication_performed,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "EtsyDraftReceipt":
        return cls(
            release_id=str(data["release_id"]),
            release_sha256=str(data["release_sha256"]),
            listing_id=int(data["listing_id"]),
            idempotency_key=str(data["idempotency_key"]),
            verification_status=str(data["verification_status"]),
            verified_remote_state_sha256=str(data["verified_remote_state_sha256"]),
            operation_ids=tuple(str(item) for item in data["operation_ids"]),
            draft_created_at=str(data["draft_created_at"]),
            publication_performed=bool(data.get("publication_performed", False)),
        )


class EtsyDraftSubmissionService:
    def __init__(
        self,
        *,
        client: EtsyReleaseClient,
        journal: OperationJournal,
        retry_policy: SubmissionRetryPolicy | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.client = client
        self.journal = journal
        self.retry_policy = retry_policy or SubmissionRetryPolicy()
        self.sleep = sleep

    def submit(self, candidate: ReleaseCandidate, artifact_root: str | Path) -> EtsyDraftReceipt:
        validate_release_candidate(candidate, artifact_root)
        self._require_journal_binding(candidate)
        cached = self.journal.receipt_for(candidate.release_id)
        if cached is not None:
            receipt = EtsyDraftReceipt.from_dict(cached)
            if receipt.release_sha256 != candidate.release_sha256:
                raise BlockedSubmissionError("Stored receipt is bound to a different release hash.")
            return receipt

        root = Path(artifact_root)
        listing_id, created_at = self._create(candidate)
        apply_attribute = getattr(self.client, "apply_listing_attribute", None)
        if callable(apply_attribute):
            for attribute_name, attribute_value in candidate.listing.attributes.items():
                attribute_hash = canonical_sha256(
                    {
                        "category": candidate.listing.category,
                        "attribute": attribute_name,
                        "value": attribute_value,
                    }
                )
                op_id = operation_id(candidate, "attribute", attribute_hash)
                self._execute(
                    candidate,
                    operation_id_value=op_id,
                    operation_type="APPLY_ATTRIBUTE",
                    artifact_hash=attribute_hash,
                    action=partial(
                        apply_attribute,
                        listing_id,
                        candidate.listing.category,
                        attribute_name,
                        attribute_value,
                    ),
                    remote_id_field="property_id",
                )
        for image in candidate.listing_images:
            op_id = operation_id(candidate, "image", "{}:{}".format(image.upload_order, image.content_hash))
            self._execute(
                candidate,
                operation_id_value=op_id,
                operation_type="UPLOAD_IMAGE",
                artifact_hash=image.content_hash,
                action=partial(
                    self.client.upload_listing_image,
                    listing_id,
                    root / image.path,
                    upload_order=image.upload_order,
                    artifact_hash=image.content_hash,
                ),
                remote_id_field="listing_image_id",
            )
        for item in candidate.customer_files:
            op_id = operation_id(candidate, "file", "{}:{}".format(item.upload_order, item.content_hash))
            self._execute(
                candidate,
                operation_id_value=op_id,
                operation_type="UPLOAD_FILE",
                artifact_hash=item.content_hash,
                action=partial(
                    self.client.upload_listing_file,
                    listing_id,
                    root / item.path,
                    upload_name=item.upload_name,
                    upload_order=item.upload_order,
                    artifact_hash=item.content_hash,
                ),
                remote_id_field="listing_file_id",
            )

        snapshot = self.client.fetch_draft(listing_id)
        verification = verify_remote_draft(candidate, listing_id, snapshot)
        verify_id = operation_id(candidate, "verify", str(listing_id))
        self.journal.record(
            operation_id_value=verify_id,
            release_id=candidate.release_id,
            release_sha256=candidate.release_sha256,
            operation_type="VERIFY_REMOTE_DRAFT",
            artifact_hash=verification.remote_state_sha256,
            attempt=1,
            status="SUCCEEDED" if verification.status == "MATCH" else "BLOCKED",
            remote_id=listing_id,
            error=None if verification.status == "MATCH" else ", ".join(verification.mismatches),
        )
        if verification.status != "MATCH":
            raise BlockedSubmissionError(
                "Remote Etsy draft does not match the release candidate: {}.".format(
                    ", ".join(verification.mismatches)
                )
            )
        operations = self.journal.operations_for(candidate.release_id)
        receipt = EtsyDraftReceipt(
            release_id=candidate.release_id,
            release_sha256=candidate.release_sha256,
            listing_id=listing_id,
            idempotency_key=release_idempotency_key(candidate),
            verification_status=verification.status,
            verified_remote_state_sha256=verification.remote_state_sha256,
            operation_ids=tuple(item.operation_id for item in operations),
            draft_created_at=created_at,
        )
        self.journal.save_receipt(candidate.release_id, receipt.to_dict())
        return receipt

    def _create(self, candidate: ReleaseCandidate) -> Tuple[int, str]:
        op_id = operation_id(candidate, "create", release_idempotency_key(candidate))
        existing = self.journal.latest(op_id)
        if existing is not None and existing.status == "SUCCEEDED":
            if existing.remote_id is None:
                raise BlockedSubmissionError("Successful draft operation is missing its Etsy listing ID.")
            return int(existing.remote_id), existing.recorded_at
        result, record = self._execute(
            candidate,
            operation_id_value=op_id,
            operation_type="CREATE_DRAFT",
            artifact_hash=candidate.release_sha256,
            action=lambda: self.client.create_draft(
                create_draft_payload(candidate),
                idempotency_key=release_idempotency_key(candidate),
            ),
            remote_id_field="listing_id",
        )
        listing_id = int(result.get("listing_id", 0))
        if listing_id < 1:
            raise BlockedSubmissionError("Etsy draft creation returned no listing ID.")
        if str(result.get("state", "")) != "draft":
            raise BlockedSubmissionError("Etsy create operation did not return a draft listing.")
        return listing_id, record.recorded_at

    def _execute(
        self,
        candidate: ReleaseCandidate,
        *,
        operation_id_value: str,
        operation_type: str,
        artifact_hash: str,
        action: Callable[[], Mapping[str, Any]],
        remote_id_field: str,
    ) -> Tuple[Mapping[str, Any], Any]:
        existing = self.journal.latest(operation_id_value)
        if existing is not None and existing.status == "SUCCEEDED":
            return {remote_id_field: existing.remote_id}, existing
        if existing is not None and existing.status in {"BLOCKED", "IN_PROGRESS"}:
            raise BlockedSubmissionError(
                "Etsy submission contains a blocked operation or uncertain write and requires operator resolution."
            )
        prior_attempt = existing.attempt if existing is not None else 0
        for invocation_attempt in range(1, self.retry_policy.max_attempts_per_invocation + 1):
            attempt = prior_attempt + invocation_attempt
            self.journal.record(
                operation_id_value=operation_id_value,
                release_id=candidate.release_id,
                release_sha256=candidate.release_sha256,
                operation_type=operation_type,
                artifact_hash=artifact_hash,
                attempt=attempt,
                status="IN_PROGRESS",
            )
            try:
                result = action()
            except RetryableEtsyError as exc:
                self.journal.record(
                    operation_id_value=operation_id_value,
                    release_id=candidate.release_id,
                    release_sha256=candidate.release_sha256,
                    operation_type=operation_type,
                    artifact_hash=artifact_hash,
                    attempt=attempt,
                    status="RETRYABLE_FAILURE",
                    error=exc,
                )
                if invocation_attempt >= self.retry_policy.max_attempts_per_invocation:
                    raise RetryableSubmissionError(str(exc)) from exc
                self.sleep(self.retry_policy.delay_for(invocation_attempt - 1))
                continue
            except Exception as exc:
                self.journal.record(
                    operation_id_value=operation_id_value,
                    release_id=candidate.release_id,
                    release_sha256=candidate.release_sha256,
                    operation_type=operation_type,
                    artifact_hash=artifact_hash,
                    attempt=attempt,
                    status="BLOCKED",
                    error=exc,
                )
                raise BlockedSubmissionError("Non-retryable Etsy operation failed.") from exc
            remote_id = result.get(remote_id_field)
            record = self.journal.record(
                operation_id_value=operation_id_value,
                release_id=candidate.release_id,
                release_sha256=candidate.release_sha256,
                operation_type=operation_type,
                artifact_hash=artifact_hash,
                attempt=attempt,
                status="SUCCEEDED",
                remote_id=remote_id,
            )
            return result, record
        raise AssertionError("Retry loop exited without a terminal result.")

    def _require_journal_binding(self, candidate: ReleaseCandidate) -> None:
        for operation in self.journal.operations_for(candidate.release_id):
            if operation.release_sha256 != candidate.release_sha256:
                raise BlockedSubmissionError(
                    "Operation journal release ID is already bound to a different content hash."
                )
