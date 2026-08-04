"""Immutable Phase 6 job, transition, failure, and artifact contracts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from types import MappingProxyType
from typing import Any, Dict, Mapping, Optional, Tuple

from planner_generator.artifacts.hashing import canonical_sha256
from planner_generator.product_specification.validation import (
    require_object_fields,
    require_unique,
    validate_identifier,
    validate_relative_path,
    validate_sha256,
)

from .dependency_graph import PipelineStage


class JobState(str, Enum):
    QUEUED = "QUEUED"
    SPECIFYING = "SPECIFYING"
    SPECIFIED = "SPECIFIED"
    DESIGNING = "DESIGNING"
    DESIGN_SELECTED = "DESIGN_SELECTED"
    COMPILING = "COMPILING"
    PRODUCT_QA = "PRODUCT_QA"
    PRODUCT_VERIFIED = "PRODUCT_VERIFIED"
    CAMPAIGN_GENERATING = "CAMPAIGN_GENERATING"
    CAMPAIGN_QA = "CAMPAIGN_QA"
    RELEASE_VERIFIED = "RELEASE_VERIFIED"
    READY_FOR_FINAL_REVIEW = "READY_FOR_FINAL_REVIEW"
    AUTO_REVISING = "AUTO_REVISING"
    RETRY_WAITING = "RETRY_WAITING"
    NEEDS_OPERATOR_REVIEW = "NEEDS_OPERATOR_REVIEW"
    QUARANTINED = "QUARANTINED"
    BLOCKED = "BLOCKED"
    CANCELLED = "CANCELLED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    REVISION_REQUESTED = "REVISION_REQUESTED"


class FailureCode(str, Enum):
    INVALID_DATE = "invalid_date"
    BROKEN_HYPERLINK = "broken_hyperlink"
    PRINT_MARGIN_FAILURE = "print_margin_failure"
    WEAK_HERO = "weak_hero"
    KEYWORD_STUFFED_TITLE = "keyword_stuffed_title"
    MISSING_COMMERCIAL_LICENSE = "missing_commercial_license"
    MOCKUP_MISMATCH = "mockup_mismatch"
    UNSUPPORTED_CLAIM = "unsupported_claim"
    PRODUCT_SPECIFICATION_CONFLICT = "product_specification_conflict"
    TEXT_OVERFLOW = "text_overflow"
    LOW_CONTRAST = "low_contrast"
    MISSING_GENERATED_VARIANT = "missing_generated_variant"
    DUPLICATE_CAMPAIGN_COMPOSITION = "duplicate_campaign_composition"
    BROWSER_TIMEOUT = "browser_timeout"
    AI_PROVIDER_TIMEOUT = "ai_provider_timeout"
    REFERENCE_TIMEOUT = "reference_timeout"
    ETSY_RATE_LIMIT = "etsy_rate_limit"
    TEMPORARY_FILESYSTEM_FAILURE = "temporary_filesystem_failure"
    PROCESS_FAILURE = "process_failure"
    CONFLICTING_REFERENCES = "conflicting_references"
    LOW_VISUAL_CONFIDENCE = "low_visual_confidence"
    UNCLEAR_BUYER_POSITIONING = "unclear_buyer_positioning"
    UNCERTAIN_COMPATIBILITY = "uncertain_compatibility"
    AMBIGUOUS_ASSET_RIGHTS = "ambiguous_asset_rights"
    NOVEL_PRODUCT_FAMILY = "novel_product_family"
    PROTECTED_REFERENCE_SIMILARITY = "protected_reference_similarity"
    INVALID_CUSTOMER_FILES = "invalid_customer_files"
    FALSE_REQUIRED_CLAIM = "false_required_claim"
    CORRUPTED_ZIP = "corrupted_zip"
    SECRET_EXPOSURE = "secret_exposure"
    MISSING_PHASE4_VERIFIED_PRODUCT = "missing_phase4_verified_product"


def _timestamp(value: str) -> str:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("timestamp must be an ISO-8601 UTC value ending in Z.")
    try:
        datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as error:
        raise ValueError("timestamp must be a valid ISO-8601 UTC value.") from error
    return value


def _hashes(values: Tuple[str, ...], field_name: str) -> Tuple[str, ...]:
    normalized = tuple(validate_sha256(value, field_name) for value in values)
    require_unique(normalized, field_name)
    return tuple(sorted(normalized))


@dataclass(frozen=True)
class ArtifactBinding:
    artifact_id: str
    stage: PipelineStage
    relative_path: str
    sha256: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "artifact_id", validate_identifier(self.artifact_id, "artifact_id"))
        if not isinstance(self.stage, PipelineStage):
            raise TypeError("stage must be a PipelineStage.")
        object.__setattr__(self, "relative_path", validate_relative_path(self.relative_path, "relative_path"))
        object.__setattr__(self, "sha256", validate_sha256(self.sha256))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ArtifactBinding":
        require_object_fields(data, ("artifact_id", "stage", "relative_path", "sha256"), label="artifact binding")
        return cls(
            artifact_id=data["artifact_id"],
            stage=PipelineStage(data["stage"]),
            relative_path=data["relative_path"],
            sha256=data["sha256"],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "artifact_id": self.artifact_id,
            "stage": self.stage.value,
            "relative_path": self.relative_path,
            "sha256": self.sha256,
        }


@dataclass(frozen=True)
class JobTransition:
    transition_id: str
    previous_state: JobState
    next_state: JobState
    timestamp: str
    input_hashes: Tuple[str, ...]
    output_hashes: Tuple[str, ...]
    qa_decision: Optional[str]
    revision_attempt: int
    failure_code: Optional[FailureCode]
    selected_remediation: Optional[str]
    subsystem_version: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "transition_id", validate_identifier(self.transition_id, "transition_id"))
        if not isinstance(self.previous_state, JobState) or not isinstance(self.next_state, JobState):
            raise TypeError("transition states must be JobState values.")
        object.__setattr__(self, "timestamp", _timestamp(self.timestamp))
        object.__setattr__(self, "input_hashes", _hashes(tuple(self.input_hashes), "input_hashes"))
        object.__setattr__(self, "output_hashes", _hashes(tuple(self.output_hashes), "output_hashes"))
        if self.qa_decision is not None and self.qa_decision not in {"PASS", "REVISE", "ESCALATE", "BLOCK"}:
            raise ValueError("qa_decision must be PASS, REVISE, ESCALATE, BLOCK, or null.")
        if isinstance(self.revision_attempt, bool) or not isinstance(self.revision_attempt, int) or self.revision_attempt < 0:
            raise ValueError("revision_attempt must be a non-negative integer.")
        if self.failure_code is not None and not isinstance(self.failure_code, FailureCode):
            raise TypeError("failure_code must be a FailureCode or None.")
        if self.selected_remediation is not None and not self.selected_remediation.strip():
            raise ValueError("selected_remediation cannot be blank.")
        object.__setattr__(self, "subsystem_version", validate_identifier(self.subsystem_version, "subsystem_version"))

    @classmethod
    def create(
        cls,
        *,
        previous_state: JobState,
        next_state: JobState,
        timestamp: str,
        input_hashes: Tuple[str, ...] = (),
        output_hashes: Tuple[str, ...] = (),
        qa_decision: Optional[str] = None,
        revision_attempt: int = 0,
        failure_code: Optional[FailureCode] = None,
        selected_remediation: Optional[str] = None,
        subsystem_version: str,
    ) -> "JobTransition":
        payload = {
            "previous_state": previous_state.value,
            "next_state": next_state.value,
            "timestamp": timestamp,
            "input_hashes": sorted(input_hashes),
            "output_hashes": sorted(output_hashes),
            "qa_decision": qa_decision,
            "revision_attempt": revision_attempt,
            "failure_code": failure_code.value if failure_code else None,
            "selected_remediation": selected_remediation,
            "subsystem_version": subsystem_version,
        }
        transition_id = "transition-{}".format(canonical_sha256(payload)[:12])
        return cls(transition_id=transition_id, **{
            "previous_state": previous_state,
            "next_state": next_state,
            "timestamp": timestamp,
            "input_hashes": input_hashes,
            "output_hashes": output_hashes,
            "qa_decision": qa_decision,
            "revision_attempt": revision_attempt,
            "failure_code": failure_code,
            "selected_remediation": selected_remediation,
            "subsystem_version": subsystem_version,
        })

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "JobTransition":
        require_object_fields(
            data,
            (
                "transition_id", "previous_state", "next_state", "timestamp", "input_hashes",
                "output_hashes", "qa_decision", "revision_attempt", "failure_code",
                "selected_remediation", "subsystem_version",
            ),
            label="job transition",
        )
        return cls(
            transition_id=data["transition_id"],
            previous_state=JobState(data["previous_state"]),
            next_state=JobState(data["next_state"]),
            timestamp=data["timestamp"],
            input_hashes=tuple(data["input_hashes"]),
            output_hashes=tuple(data["output_hashes"]),
            qa_decision=data["qa_decision"],
            revision_attempt=data["revision_attempt"],
            failure_code=FailureCode(data["failure_code"]) if data["failure_code"] else None,
            selected_remediation=data["selected_remediation"],
            subsystem_version=data["subsystem_version"],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "transition_id": self.transition_id,
            "previous_state": self.previous_state.value,
            "next_state": self.next_state.value,
            "timestamp": self.timestamp,
            "input_hashes": list(self.input_hashes),
            "output_hashes": list(self.output_hashes),
            "qa_decision": self.qa_decision,
            "revision_attempt": self.revision_attempt,
            "failure_code": self.failure_code.value if self.failure_code else None,
            "selected_remediation": self.selected_remediation,
            "subsystem_version": self.subsystem_version,
        }


@dataclass(frozen=True)
class ProductJob:
    schema_version: str
    job_id: str
    candidate_id: str
    product_id: str
    revision: int
    run_id: str
    state: JobState
    attempt: int
    total_revision_attempts: int
    stage_attempts: Mapping[str, int]
    artifacts: Tuple[ArtifactBinding, ...]
    invalidated_artifact_ids: Tuple[str, ...]
    transitions: Tuple[JobTransition, ...]
    parent_job_id: Optional[str]

    def __post_init__(self) -> None:
        if self.schema_version != "1.0":
            raise ValueError("Unsupported product job schema_version.")
        for field_name in ("job_id", "candidate_id", "product_id", "run_id"):
            object.__setattr__(self, field_name, validate_identifier(getattr(self, field_name), field_name))
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 1:
            raise ValueError("revision must be a positive integer.")
        if not isinstance(self.state, JobState):
            raise TypeError("state must be a JobState.")
        for field_name in ("attempt", "total_revision_attempts"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value < (1 if field_name == "attempt" else 0):
                raise ValueError("{} has an invalid value.".format(field_name))
        if not isinstance(self.stage_attempts, Mapping):
            raise TypeError("stage_attempts must be a mapping.")
        attempts = {}
        for key, value in self.stage_attempts.items():
            PipelineStage(key)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError("stage_attempts values must be positive integers.")
            attempts[key] = value
        object.__setattr__(self, "stage_attempts", MappingProxyType(dict(sorted(attempts.items()))))
        artifacts = tuple(self.artifacts)
        if any(not isinstance(item, ArtifactBinding) for item in artifacts):
            raise TypeError("artifacts must contain ArtifactBinding values.")
        require_unique(tuple(item.artifact_id for item in artifacts), "artifact_id")
        object.__setattr__(self, "artifacts", tuple(sorted(artifacts, key=lambda item: item.artifact_id)))
        invalidated = tuple(validate_identifier(item, "invalidated_artifact_id") for item in self.invalidated_artifact_ids)
        require_unique(invalidated, "invalidated_artifact_id")
        object.__setattr__(self, "invalidated_artifact_ids", tuple(sorted(invalidated)))
        transitions = tuple(self.transitions)
        if any(not isinstance(item, JobTransition) for item in transitions):
            raise TypeError("transitions must contain JobTransition values.")
        object.__setattr__(self, "transitions", transitions)
        if self.parent_job_id is not None:
            object.__setattr__(self, "parent_job_id", validate_identifier(self.parent_job_id, "parent_job_id"))

    @property
    def history_sha256(self) -> str:
        return canonical_sha256(self._payload())

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProductJob":
        require_object_fields(
            data,
            (
                "schema_version", "job_id", "candidate_id", "product_id", "revision", "run_id",
                "state", "attempt", "total_revision_attempts", "stage_attempts", "artifacts",
                "invalidated_artifact_ids", "transitions", "parent_job_id", "history_sha256",
            ),
            label="product job",
        )
        job = cls(
            schema_version=data["schema_version"],
            job_id=data["job_id"],
            candidate_id=data["candidate_id"],
            product_id=data["product_id"],
            revision=data["revision"],
            run_id=data["run_id"],
            state=JobState(data["state"]),
            attempt=data["attempt"],
            total_revision_attempts=data["total_revision_attempts"],
            stage_attempts=data["stage_attempts"],
            artifacts=tuple(ArtifactBinding.from_dict(item) for item in data["artifacts"]),
            invalidated_artifact_ids=tuple(data["invalidated_artifact_ids"]),
            transitions=tuple(JobTransition.from_dict(item) for item in data["transitions"]),
            parent_job_id=data["parent_job_id"],
        )
        if job.history_sha256 != data["history_sha256"]:
            raise ValueError("Product job history_sha256 does not match its immutable contents.")
        return job

    def _payload(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "job_id": self.job_id,
            "candidate_id": self.candidate_id,
            "product_id": self.product_id,
            "revision": self.revision,
            "run_id": self.run_id,
            "state": self.state.value,
            "attempt": self.attempt,
            "total_revision_attempts": self.total_revision_attempts,
            "stage_attempts": dict(self.stage_attempts),
            "artifacts": [item.to_dict() for item in self.artifacts],
            "invalidated_artifact_ids": list(self.invalidated_artifact_ids),
            "transitions": [item.to_dict() for item in self.transitions],
            "parent_job_id": self.parent_job_id,
        }

    def to_dict(self) -> Dict[str, Any]:
        payload = self._payload()
        payload["history_sha256"] = self.history_sha256
        return payload
