"""Immutable, versioned quality-assurance contracts."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Any, ClassVar, Dict, Iterable, Sequence, Tuple, Type, TypeVar

if TYPE_CHECKING:
    from .evidence import ClaimEvidence


SCHEMA_VERSION = "1.0"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_EnumT = TypeVar("_EnumT", bound=Enum)


class Severity(str, Enum):
    """Policy severity when a quality check fails."""

    ADVISORY = "ADVISORY"
    HARD = "HARD"


class RevisionDecision(str, Enum):
    """The only allowed next actions for a generated product revision."""

    PASS = "PASS"
    REVISE = "REVISE"
    ESCALATE = "ESCALATE"
    BLOCK = "BLOCK"


def _non_empty(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


def validate_sha256(value: object, field_name: str) -> str:
    """Return a canonical SHA-256 digest or raise a field-specific error."""

    digest = _non_empty(value, field_name)
    if not _SHA256_RE.fullmatch(digest):
        raise ValueError(f"{field_name} must be a lowercase 64-character SHA-256 digest")
    return digest


def _enum_value(value: object, enum_type: Type[_EnumT], field_name: str) -> _EnumT:
    if isinstance(value, enum_type):
        return value
    if isinstance(value, str):
        try:
            return enum_type(value.upper())
        except ValueError:
            pass
    allowed = ", ".join(item.value for item in enum_type)
    raise ValueError(f"{field_name} must be one of: {allowed}")


def _schema_version(value: object) -> str:
    version = _non_empty(value, "schema_version")
    if version != SCHEMA_VERSION:
        raise ValueError(
            f"Unsupported quality schema_version '{version}'; expected '{SCHEMA_VERSION}'"
        )
    return version


def _string_tuple(values: Iterable[object], field_name: str) -> Tuple[str, ...]:
    normalized = tuple(_non_empty(value, field_name) for value in values)
    if len(set(normalized)) != len(normalized):
        raise ValueError(f"{field_name} cannot contain duplicate values")
    return normalized


def _require_closed_dict(
    data: Dict[str, Any],
    *,
    required: Sequence[str],
    allowed: Sequence[str],
    contract_name: str,
) -> None:
    if not isinstance(data, dict):
        raise ValueError(f"{contract_name} must be a mapping")
    missing = sorted(set(required).difference(data))
    if missing:
        raise ValueError(f"{contract_name} is missing fields: {', '.join(missing)}")
    unexpected = sorted(set(data).difference(allowed))
    if unexpected:
        raise ValueError(f"{contract_name} has unknown fields: {', '.join(unexpected)}")


@dataclass(frozen=True)
class QAResult:
    """The immutable outcome of evaluating one registered quality policy."""

    policy_id: str
    passed: bool
    severity: Severity
    score: float
    message: str
    requires_human_review: bool = False
    evidence_refs: Sequence[str] = ()
    schema_version: str = SCHEMA_VERSION

    CURRENT_SCHEMA_VERSION: ClassVar[str] = SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "policy_id", _non_empty(self.policy_id, "policy_id"))
        if not isinstance(self.passed, bool):
            raise ValueError("passed must be a boolean")
        object.__setattr__(self, "severity", _enum_value(self.severity, Severity, "severity"))
        if isinstance(self.score, bool) or not isinstance(self.score, (int, float)):
            raise ValueError("score must be a number between 0 and 1")
        score = float(self.score)
        if not math.isfinite(score) or not 0.0 <= score <= 1.0:
            raise ValueError("score must be a finite number between 0 and 1")
        object.__setattr__(self, "score", score)
        object.__setattr__(self, "message", _non_empty(self.message, "message"))
        if not isinstance(self.requires_human_review, bool):
            raise ValueError("requires_human_review must be a boolean")
        object.__setattr__(
            self,
            "evidence_refs",
            _string_tuple(self.evidence_refs, "evidence_refs"),
        )
        object.__setattr__(self, "schema_version", _schema_version(self.schema_version))

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "QAResult":
        fields = (
            "schema_version",
            "policy_id",
            "passed",
            "severity",
            "score",
            "message",
            "requires_human_review",
            "evidence_refs",
        )
        _require_closed_dict(
            data, required=fields, allowed=fields, contract_name="QAResult"
        )
        return cls(
            policy_id=data["policy_id"],
            passed=data["passed"],
            severity=data["severity"],
            score=data["score"],
            message=data["message"],
            requires_human_review=data["requires_human_review"],
            evidence_refs=data["evidence_refs"],
            schema_version=data["schema_version"],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "policy_id": self.policy_id,
            "passed": self.passed,
            "severity": self.severity.value,
            "score": self.score,
            "message": self.message,
            "requires_human_review": self.requires_human_review,
            "evidence_refs": list(self.evidence_refs),
        }


@dataclass(frozen=True)
class QualityPolicy:
    """Declarative policy metadata; evaluation logic lives in the registry."""

    policy_id: str
    severity: Severity
    weight: float
    requires_human_review_on_fail: bool = False
    schema_version: str = SCHEMA_VERSION

    CURRENT_SCHEMA_VERSION: ClassVar[str] = SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "policy_id", _non_empty(self.policy_id, "policy_id"))
        object.__setattr__(self, "severity", _enum_value(self.severity, Severity, "severity"))
        if isinstance(self.weight, bool) or not isinstance(self.weight, (int, float)):
            raise ValueError("weight must be a positive finite number")
        weight = float(self.weight)
        if not math.isfinite(weight) or weight <= 0:
            raise ValueError("weight must be a positive finite number")
        object.__setattr__(self, "weight", weight)
        if not isinstance(self.requires_human_review_on_fail, bool):
            raise ValueError("requires_human_review_on_fail must be a boolean")
        object.__setattr__(self, "schema_version", _schema_version(self.schema_version))

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "QualityPolicy":
        fields = (
            "schema_version",
            "policy_id",
            "severity",
            "weight",
            "requires_human_review_on_fail",
        )
        _require_closed_dict(
            data, required=fields, allowed=fields, contract_name="QualityPolicy"
        )
        return cls(
            policy_id=data["policy_id"],
            severity=data["severity"],
            weight=data["weight"],
            requires_human_review_on_fail=data["requires_human_review_on_fail"],
            schema_version=data["schema_version"],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "policy_id": self.policy_id,
            "severity": self.severity.value,
            "weight": self.weight,
            "requires_human_review_on_fail": self.requires_human_review_on_fail,
        }


def decide_revision(results: Iterable[QAResult]) -> RevisionDecision:
    """Derive the next action using fixed, score-independent precedence.

    A failed hard policy always blocks. Remaining failed policies escalate when
    human review is required, otherwise they request revision. Passing scores
    and result order can never offset a failure.
    """

    failed = tuple(result for result in results if not result.passed)
    if any(result.severity is Severity.HARD for result in failed):
        return RevisionDecision.BLOCK
    if any(result.requires_human_review for result in failed):
        return RevisionDecision.ESCALATE
    if failed:
        return RevisionDecision.REVISE
    return RevisionDecision.PASS


@dataclass(frozen=True)
class QualityReport:
    """Versioned QA report bound to exact spec and artifact-manifest digests."""

    spec_sha256: str
    artifact_manifest_sha256: str
    results: Sequence[QAResult]
    decision: RevisionDecision
    claim_evidence: Sequence["ClaimEvidence"] = ()
    schema_version: str = SCHEMA_VERSION

    CURRENT_SCHEMA_VERSION: ClassVar[str] = SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "spec_sha256", validate_sha256(self.spec_sha256, "spec_sha256")
        )
        object.__setattr__(
            self,
            "artifact_manifest_sha256",
            validate_sha256(
                self.artifact_manifest_sha256, "artifact_manifest_sha256"
            ),
        )
        sorted_results = tuple(sorted(self.results, key=lambda item: item.policy_id))
        policy_ids = tuple(result.policy_id for result in sorted_results)
        if len(set(policy_ids)) != len(policy_ids):
            duplicates = sorted(
                policy_id for policy_id in set(policy_ids) if policy_ids.count(policy_id) > 1
            )
            raise ValueError(f"Duplicate QA result policy IDs: {', '.join(duplicates)}")
        object.__setattr__(self, "results", sorted_results)
        from .evidence import ClaimEvidence

        claim_evidence = tuple(self.claim_evidence)
        if any(not isinstance(item, ClaimEvidence) for item in claim_evidence):
            raise TypeError("claim_evidence must contain only ClaimEvidence values")
        evidence_keys = tuple(
            (item.claim_id, item.artifact_id) for item in claim_evidence
        )
        if len(set(evidence_keys)) != len(evidence_keys):
            raise ValueError("Duplicate claim evidence binding")
        if any(item.spec_sha256 != self.spec_sha256 for item in claim_evidence):
            raise ValueError("Claim evidence spec_sha256 must match the quality report")
        object.__setattr__(
            self,
            "claim_evidence",
            tuple(sorted(claim_evidence, key=lambda item: (item.claim_id, item.artifact_id))),
        )
        decision = _enum_value(self.decision, RevisionDecision, "decision")
        expected = decide_revision(sorted_results)
        if decision is not expected:
            raise ValueError(
                f"Quality report decision {decision.value} does not match derived "
                f"decision {expected.value}"
            )
        object.__setattr__(self, "decision", decision)
        object.__setattr__(self, "schema_version", _schema_version(self.schema_version))

    @classmethod
    def from_results(
        cls,
        *,
        spec_sha256: str,
        artifact_manifest_sha256: str,
        results: Sequence[QAResult],
        claim_evidence: Sequence["ClaimEvidence"] = (),
        schema_version: str = SCHEMA_VERSION,
    ) -> "QualityReport":
        materialized = tuple(results)
        return cls(
            spec_sha256=spec_sha256,
            artifact_manifest_sha256=artifact_manifest_sha256,
            results=materialized,
            decision=decide_revision(materialized),
            claim_evidence=tuple(claim_evidence),
            schema_version=schema_version,
        )

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "QualityReport":
        from .evidence import ClaimEvidence

        fields = (
            "schema_version",
            "spec_sha256",
            "artifact_manifest_sha256",
            "results",
            "decision",
            "claim_evidence",
        )
        _require_closed_dict(
            data, required=fields, allowed=fields, contract_name="QualityReport"
        )
        return cls(
            spec_sha256=data["spec_sha256"],
            artifact_manifest_sha256=data["artifact_manifest_sha256"],
            results=tuple(QAResult.from_dict(item) for item in data["results"]),
            decision=data["decision"],
            claim_evidence=tuple(
                ClaimEvidence.from_dict(item)
                for item in data["claim_evidence"]
            ),
            schema_version=data["schema_version"],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "spec_sha256": self.spec_sha256,
            "artifact_manifest_sha256": self.artifact_manifest_sha256,
            "results": [result.to_dict() for result in self.results],
            "decision": self.decision.value,
            "claim_evidence": [item.to_dict() for item in self.claim_evidence],
        }
