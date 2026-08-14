"""Final Etsy-draft decisions bound to exact local and remote state hashes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from planner_generator.artifacts.hashing import canonical_sha256
from planner_generator.product_specification.validation import validate_sha256
from planner_generator.publishing.etsy.submission import EtsyDraftReceipt
from planner_generator.release.models import ReleaseCandidate


@dataclass(frozen=True)
class EtsyDraftApproval:
    release_id: str
    release_sha256: str
    etsy_listing_id: int
    remote_state_sha256: str
    draft_receipt_sha256: str
    operator: str
    approved_at: str
    decision: str = "APPROVE"

    @property
    def approval_sha256(self) -> str:
        return canonical_sha256(self.to_dict())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": "1.0",
            "release_id": self.release_id,
            "release_sha256": self.release_sha256,
            "etsy_listing_id": self.etsy_listing_id,
            "remote_state_sha256": self.remote_state_sha256,
            "draft_receipt_sha256": self.draft_receipt_sha256,
            "operator": self.operator,
            "approved_at": self.approved_at,
            "decision": self.decision,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EtsyDraftApproval":
        expected = {
            "schema_version", "release_id", "release_sha256", "etsy_listing_id",
            "remote_state_sha256", "draft_receipt_sha256", "operator", "approved_at", "decision",
        }
        if set(data) != expected or data.get("schema_version") != "1.0" or data.get("decision") != "APPROVE":
            raise ValueError("Invalid Etsy draft approval record.")
        return cls(
            release_id=str(data["release_id"]),
            release_sha256=validate_sha256(data["release_sha256"], "release_sha256"),
            etsy_listing_id=int(data["etsy_listing_id"]),
            remote_state_sha256=validate_sha256(data["remote_state_sha256"], "remote_state_sha256"),
            draft_receipt_sha256=validate_sha256(data["draft_receipt_sha256"], "draft_receipt_sha256"),
            operator=str(data["operator"]),
            approved_at=str(data["approved_at"]),
            decision="APPROVE",
        )


@dataclass(frozen=True)
class EtsyDraftDecision:
    release_id: str
    release_sha256: str
    etsy_listing_id: int
    remote_state_sha256: str
    operator: str
    decided_at: str
    decision: str
    reason: str
    release_status: str
    next_product_revision: Optional[int] = None

    @property
    def decision_sha256(self) -> str:
        return canonical_sha256(self.to_dict())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": "1.0",
            "release_id": self.release_id,
            "release_sha256": self.release_sha256,
            "etsy_listing_id": self.etsy_listing_id,
            "remote_state_sha256": self.remote_state_sha256,
            "operator": self.operator,
            "decided_at": self.decided_at,
            "decision": self.decision,
            "reason": self.reason,
            "release_status": self.release_status,
            "next_product_revision": self.next_product_revision,
        }


def approve_draft(
    candidate: ReleaseCandidate,
    receipt: EtsyDraftReceipt,
    *,
    operator: str,
    timestamp: str,
) -> EtsyDraftApproval:
    if receipt.release_id != candidate.release_id or receipt.release_sha256 != candidate.release_sha256:
        raise ValueError("Draft receipt is not bound to this exact release candidate.")
    if receipt.verification_status != "MATCH":
        raise ValueError("Only a matching verified Etsy draft can be approved.")
    validate_sha256(receipt.verified_remote_state_sha256, "verified_remote_state_sha256")
    if not isinstance(operator, str) or not operator.strip():
        raise ValueError("operator must be non-empty.")
    if not isinstance(timestamp, str) or not timestamp.endswith("Z"):
        raise ValueError("approval timestamp must be an explicit UTC timestamp.")
    return EtsyDraftApproval(
        release_id=candidate.release_id,
        release_sha256=candidate.release_sha256,
        etsy_listing_id=receipt.listing_id,
        remote_state_sha256=receipt.verified_remote_state_sha256,
        draft_receipt_sha256=receipt.receipt_sha256,
        operator=" ".join(operator.split()),
        approved_at=timestamp,
    )


def approval_is_current(
    approval: EtsyDraftApproval,
    candidate: ReleaseCandidate,
    *,
    remote_state_sha256: str,
) -> bool:
    return (
        approval.decision == "APPROVE"
        and approval.release_id == candidate.release_id
        and approval.release_sha256 == candidate.release_sha256
        and approval.remote_state_sha256 == remote_state_sha256
    )


def reject_draft(
    candidate: ReleaseCandidate,
    receipt: EtsyDraftReceipt,
    *,
    operator: str,
    reason: str,
    timestamp: str,
) -> EtsyDraftDecision:
    return _record_decision(
        candidate,
        receipt,
        operator=operator,
        reason=reason,
        timestamp=timestamp,
        decision="REJECT",
        release_status="QUARANTINED",
    )


def request_revision(
    candidate: ReleaseCandidate,
    receipt: EtsyDraftReceipt,
    *,
    operator: str,
    reason: str,
    timestamp: str,
) -> EtsyDraftDecision:
    return _record_decision(
        candidate,
        receipt,
        operator=operator,
        reason=reason,
        timestamp=timestamp,
        decision="REQUEST_REVISION",
        release_status="REVISION_REQUESTED",
        next_product_revision=candidate.product_revision + 1,
    )


def _record_decision(
    candidate: ReleaseCandidate,
    receipt: EtsyDraftReceipt,
    *,
    operator: str,
    reason: str,
    timestamp: str,
    decision: str,
    release_status: str,
    next_product_revision: Optional[int] = None,
) -> EtsyDraftDecision:
    if receipt.release_id != candidate.release_id or receipt.release_sha256 != candidate.release_sha256:
        raise ValueError("Draft receipt is not bound to this exact release candidate.")
    if not isinstance(operator, str) or not operator.strip():
        raise ValueError("operator must be non-empty.")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("decision reason must be non-empty.")
    if not isinstance(timestamp, str) or not timestamp.endswith("Z"):
        raise ValueError("decision timestamp must be an explicit UTC timestamp.")
    return EtsyDraftDecision(
        release_id=candidate.release_id,
        release_sha256=candidate.release_sha256,
        etsy_listing_id=receipt.listing_id,
        remote_state_sha256=receipt.verified_remote_state_sha256,
        operator=" ".join(operator.split()),
        decided_at=timestamp,
        decision=decision,
        reason=" ".join(reason.split()),
        release_status=release_status,
        next_product_revision=next_product_revision,
    )
