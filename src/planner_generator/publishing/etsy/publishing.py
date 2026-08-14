"""Separate, explicit live publication after exact Etsy draft approval."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict

from planner_generator.artifacts.hashing import canonical_sha256
from planner_generator.publishing.etsy.idempotency import operation_id
from planner_generator.publishing.etsy.operations import (
    OperationJournal,
    RetryableEtsyError,
    UncertainEtsyWriteError,
)
from planner_generator.publishing.etsy.submission import EtsyDraftReceipt, EtsyReleaseClient
from planner_generator.publishing.etsy.verification import remote_state_sha256
from planner_generator.release.approvals import EtsyDraftApproval, approval_is_current
from planner_generator.release.models import ReleaseCandidate


class LivePublishConfirmationRequired(RuntimeError):
    pass


class StaleDraftApprovalError(RuntimeError):
    pass


class PublicationReconciliationRequired(RuntimeError):
    pass


@dataclass(frozen=True)
class EtsyPublicationReceipt:
    release_id: str
    release_sha256: str
    etsy_listing_id: int
    etsy_listing_url: str
    approved_remote_state_sha256: str
    approval_sha256: str
    publication_status: str

    @property
    def receipt_sha256(self) -> str:
        return canonical_sha256(self.to_dict())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": "1.0",
            "release_id": self.release_id,
            "release_sha256": self.release_sha256,
            "etsy_listing_id": self.etsy_listing_id,
            "etsy_listing_url": self.etsy_listing_url,
            "approved_remote_state_sha256": self.approved_remote_state_sha256,
            "approval_sha256": self.approval_sha256,
            "publication_status": self.publication_status,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EtsyPublicationReceipt":
        return cls(
            release_id=str(data["release_id"]),
            release_sha256=str(data["release_sha256"]),
            etsy_listing_id=int(data["etsy_listing_id"]),
            etsy_listing_url=str(data["etsy_listing_url"]),
            approved_remote_state_sha256=str(data["approved_remote_state_sha256"]),
            approval_sha256=str(data["approval_sha256"]),
            publication_status=str(data["publication_status"]),
        )


def publish_approved(
    client: EtsyReleaseClient,
    candidate: ReleaseCandidate,
    draft_receipt: EtsyDraftReceipt,
    approval: EtsyDraftApproval,
    *,
    confirm_live: bool,
    journal: OperationJournal,
) -> EtsyPublicationReceipt:
    if confirm_live is not True:
        raise LivePublishConfirmationRequired("Live publication requires --confirm-live.")
    if draft_receipt.receipt_sha256 != approval.draft_receipt_sha256:
        raise StaleDraftApprovalError("Draft receipt changed after approval.")
    if approval.etsy_listing_id != draft_receipt.listing_id:
        raise StaleDraftApprovalError("Approval is bound to a different Etsy listing.")
    publish_operation_id = operation_id(candidate, "publish", approval.approval_sha256)
    existing = journal.latest(publish_operation_id)
    cached = journal.publication_for(candidate.release_id)
    if existing is not None and existing.status == "SUCCEEDED" and cached is not None:
        publication = EtsyPublicationReceipt.from_dict(dict(cached))
        if publication.approval_sha256 != approval.approval_sha256:
            raise StaleDraftApprovalError("Stored publication is bound to a different approval.")
        return publication
    if existing is not None and existing.status in {"SUCCEEDED", "IN_PROGRESS", "BLOCKED"}:
        raise PublicationReconciliationRequired(
            "Publication journal requires reconciliation before another live action."
        )
    attempt = existing.attempt + 1 if existing is not None else 1
    if attempt > 3:
        raise PublicationReconciliationRequired("Publication retry budget is exhausted.")
    snapshot = client.fetch_draft(draft_receipt.listing_id)
    current_hash = remote_state_sha256(snapshot)
    if not approval_is_current(approval, candidate, remote_state_sha256=current_hash):
        raise StaleDraftApprovalError("Remote Etsy draft changed after approval.")
    if str(snapshot.get("state", "")) != "draft":
        raise StaleDraftApprovalError("Approved Etsy listing is no longer a draft.")
    journal.record(
        operation_id_value=publish_operation_id,
        release_id=candidate.release_id,
        release_sha256=candidate.release_sha256,
        operation_type="PUBLISH_LISTING",
        artifact_hash=approval.approval_sha256,
        attempt=attempt,
        status="IN_PROGRESS",
        remote_id=draft_receipt.listing_id,
    )
    try:
        response = client.publish_listing(draft_receipt.listing_id)
    except RetryableEtsyError as exc:
        journal.record(
            operation_id_value=publish_operation_id,
            release_id=candidate.release_id,
            release_sha256=candidate.release_sha256,
            operation_type="PUBLISH_LISTING",
            artifact_hash=approval.approval_sha256,
            attempt=attempt,
            status="RETRYABLE_FAILURE",
            remote_id=draft_receipt.listing_id,
            error=exc,
        )
        raise
    except UncertainEtsyWriteError as exc:
        journal.record(
            operation_id_value=publish_operation_id,
            release_id=candidate.release_id,
            release_sha256=candidate.release_sha256,
            operation_type="PUBLISH_LISTING",
            artifact_hash=approval.approval_sha256,
            attempt=attempt,
            status="BLOCKED",
            remote_id=draft_receipt.listing_id,
            error=exc,
        )
        raise PublicationReconciliationRequired(
            "Live publication outcome is uncertain; reconcile Etsy before retrying."
        ) from exc
    except Exception as exc:
        journal.record(
            operation_id_value=publish_operation_id,
            release_id=candidate.release_id,
            release_sha256=candidate.release_sha256,
            operation_type="PUBLISH_LISTING",
            artifact_hash=approval.approval_sha256,
            attempt=attempt,
            status="BLOCKED",
            remote_id=draft_receipt.listing_id,
            error=exc,
        )
        raise
    if str(response.get("state", "")) != "active":
        journal.record(
            operation_id_value=publish_operation_id,
            release_id=candidate.release_id,
            release_sha256=candidate.release_sha256,
            operation_type="PUBLISH_LISTING",
            artifact_hash=approval.approval_sha256,
            attempt=attempt,
            status="BLOCKED",
            remote_id=draft_receipt.listing_id,
            error="Etsy did not confirm active state.",
        )
        raise RuntimeError("Etsy did not confirm the listing as active.")
    publication = EtsyPublicationReceipt(
        release_id=candidate.release_id,
        release_sha256=candidate.release_sha256,
        etsy_listing_id=draft_receipt.listing_id,
        etsy_listing_url=str(response.get("url", "")),
        approved_remote_state_sha256=current_hash,
        approval_sha256=approval.approval_sha256,
        publication_status="PUBLISHED",
    )
    journal.record(
        operation_id_value=publish_operation_id,
        release_id=candidate.release_id,
        release_sha256=candidate.release_sha256,
        operation_type="PUBLISH_LISTING",
        artifact_hash=approval.approval_sha256,
        attempt=attempt,
        status="SUCCEEDED",
        remote_id=draft_receipt.listing_id,
    )
    journal.save_publication(candidate.release_id, publication.to_dict())
    return publication
