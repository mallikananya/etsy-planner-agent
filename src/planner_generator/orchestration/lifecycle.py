"""Closed Phase 6 lifecycle transition policy."""

from __future__ import annotations

from dataclasses import replace
from typing import Optional, Tuple

from .models import FailureCode, JobState, JobTransition, ProductJob


class InvalidTransitionError(ValueError):
    """Raised when a caller tries to bypass the closed job lifecycle."""


PROCESSING_STATES = {
    JobState.SPECIFYING,
    JobState.DESIGNING,
    JobState.COMPILING,
    JobState.PRODUCT_QA,
    JobState.CAMPAIGN_GENERATING,
    JobState.CAMPAIGN_QA,
    JobState.RELEASE_VERIFIED,
}


ALLOWED_TRANSITIONS = {
    JobState.QUEUED: {JobState.SPECIFYING, JobState.CANCELLED},
    JobState.SPECIFYING: {JobState.SPECIFIED},
    JobState.SPECIFIED: {JobState.DESIGNING},
    JobState.DESIGNING: {JobState.DESIGN_SELECTED},
    JobState.DESIGN_SELECTED: {JobState.COMPILING},
    JobState.COMPILING: {JobState.PRODUCT_QA},
    JobState.PRODUCT_QA: {JobState.PRODUCT_VERIFIED},
    JobState.PRODUCT_VERIFIED: {JobState.CAMPAIGN_GENERATING},
    JobState.CAMPAIGN_GENERATING: {JobState.CAMPAIGN_QA},
    JobState.CAMPAIGN_QA: {JobState.RELEASE_VERIFIED},
    JobState.RELEASE_VERIFIED: {JobState.READY_FOR_FINAL_REVIEW},
    JobState.READY_FOR_FINAL_REVIEW: {
        JobState.APPROVED,
        JobState.REJECTED,
        JobState.REVISION_REQUESTED,
    },
    JobState.NEEDS_OPERATOR_REVIEW: {
        JobState.REJECTED,
        JobState.REVISION_REQUESTED,
    },
    JobState.AUTO_REVISING: PROCESSING_STATES,
    JobState.RETRY_WAITING: PROCESSING_STATES,
}
for source in tuple(PROCESSING_STATES):
    ALLOWED_TRANSITIONS[source] = set(ALLOWED_TRANSITIONS.get(source, set())) | {
        JobState.AUTO_REVISING,
        JobState.RETRY_WAITING,
        JobState.NEEDS_OPERATOR_REVIEW,
        JobState.QUARANTINED,
        JobState.BLOCKED,
        JobState.CANCELLED,
    }


def transition_job(
    job: ProductJob,
    next_state: JobState,
    *,
    timestamp: str,
    input_hashes: Tuple[str, ...] = (),
    output_hashes: Tuple[str, ...] = (),
    qa_decision: Optional[str] = None,
    failure_code: Optional[FailureCode] = None,
    selected_remediation: Optional[str] = None,
    subsystem_version: str,
) -> ProductJob:
    if next_state not in ALLOWED_TRANSITIONS.get(job.state, set()):
        raise InvalidTransitionError(
            "Invalid product job transition: {} -> {}.".format(job.state.value, next_state.value)
        )
    transition = JobTransition.create(
        previous_state=job.state,
        next_state=next_state,
        timestamp=timestamp,
        input_hashes=input_hashes,
        output_hashes=output_hashes,
        qa_decision=qa_decision,
        revision_attempt=job.total_revision_attempts,
        failure_code=failure_code,
        selected_remediation=selected_remediation,
        subsystem_version=subsystem_version,
    )
    return replace(job, state=next_state, transitions=(*job.transitions, transition))
