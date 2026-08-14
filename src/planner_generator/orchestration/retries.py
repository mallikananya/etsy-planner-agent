"""Typed failure classification and bounded deterministic retry planning."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Tuple

from .dependency_graph import InvalidationPlan, PipelineStage, invalidation_plan
from .models import FailureCode, JobState, ProductJob


class FailureClass(str, Enum):
    AUTOMATICALLY_REPAIRABLE = "automatically_repairable"
    RETRYABLE_EXTERNAL = "retryable_external"
    OPERATOR_ESCALATION = "operator_escalation"
    HARD_BLOCK = "hard_block"


class RetryAction(str, Enum):
    RETRY = "RETRY"
    ESCALATE = "ESCALATE"
    QUARANTINE = "QUARANTINE"
    BLOCK = "BLOCK"


@dataclass(frozen=True)
class RetryPolicy:
    maximum_revision_attempts_per_stage: int
    maximum_total_attempts_per_product: int
    external_backoff_seconds: Tuple[int, ...] = (5, 15, 60)

    def __post_init__(self) -> None:
        for field_name in (
            "maximum_revision_attempts_per_stage",
            "maximum_total_attempts_per_product",
        ):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 100:
                raise ValueError("{} must be an integer from 1 through 100.".format(field_name))
        backoff = tuple(self.external_backoff_seconds)
        if not backoff or any(isinstance(item, bool) or not isinstance(item, int) or item < 0 for item in backoff):
            raise ValueError("external_backoff_seconds must contain non-negative integers.")
        object.__setattr__(self, "external_backoff_seconds", backoff)


@dataclass(frozen=True)
class RetryPlan:
    action: RetryAction
    failure_class: FailureClass
    next_state: JobState
    backoff_seconds: int
    invalidation: InvalidationPlan
    remediation: str


AUTOMATIC_FAILURES = frozenset(
    {
        FailureCode.INVALID_DATE,
        FailureCode.BROKEN_HYPERLINK,
        FailureCode.PRINT_MARGIN_FAILURE,
        FailureCode.WEAK_HERO,
        FailureCode.KEYWORD_STUFFED_TITLE,
        FailureCode.MOCKUP_MISMATCH,
        FailureCode.UNSUPPORTED_CLAIM,
        FailureCode.TEXT_OVERFLOW,
        FailureCode.LOW_CONTRAST,
        FailureCode.MISSING_GENERATED_VARIANT,
        FailureCode.DUPLICATE_CAMPAIGN_COMPOSITION,
    }
)
EXTERNAL_FAILURES = frozenset(
    {
        FailureCode.BROWSER_TIMEOUT,
        FailureCode.AI_PROVIDER_TIMEOUT,
        FailureCode.REFERENCE_TIMEOUT,
        FailureCode.ETSY_RATE_LIMIT,
        FailureCode.TEMPORARY_FILESYSTEM_FAILURE,
        FailureCode.PROCESS_FAILURE,
    }
)
OPERATOR_FAILURES = frozenset(
    {
        FailureCode.CONFLICTING_REFERENCES,
        FailureCode.LOW_VISUAL_CONFIDENCE,
        FailureCode.UNCLEAR_BUYER_POSITIONING,
        FailureCode.UNCERTAIN_COMPATIBILITY,
        FailureCode.AMBIGUOUS_ASSET_RIGHTS,
        FailureCode.NOVEL_PRODUCT_FAMILY,
        FailureCode.PROTECTED_REFERENCE_SIMILARITY,
        FailureCode.MISSING_PHASE4_VERIFIED_PRODUCT,
    }
)


def classify_failure(failure_code: FailureCode) -> FailureClass:
    if failure_code in AUTOMATIC_FAILURES:
        return FailureClass.AUTOMATICALLY_REPAIRABLE
    if failure_code in EXTERNAL_FAILURES:
        return FailureClass.RETRYABLE_EXTERNAL
    if failure_code in OPERATOR_FAILURES:
        return FailureClass.OPERATOR_ESCALATION
    return FailureClass.HARD_BLOCK


def plan_retry(
    job: ProductJob,
    *,
    failure_code: FailureCode,
    failed_stage: PipelineStage,
    policy: RetryPolicy,
    stage_attempt: int = 1,
) -> RetryPlan:
    failure_class = classify_failure(failure_code)
    invalidation = invalidation_plan(failure_code)
    if failure_class is FailureClass.HARD_BLOCK:
        return RetryPlan(
            RetryAction.BLOCK,
            failure_class,
            JobState.BLOCKED,
            0,
            invalidation,
            "Hard policy failure; no retry is permitted.",
        )
    if failure_class is FailureClass.OPERATOR_ESCALATION:
        return RetryPlan(
            RetryAction.ESCALATE,
            failure_class,
            JobState.NEEDS_OPERATOR_REVIEW,
            0,
            invalidation,
            "Operator judgment is required.",
        )
    exhausted = (
        stage_attempt > policy.maximum_revision_attempts_per_stage
        or job.total_revision_attempts >= policy.maximum_total_attempts_per_product
    )
    if exhausted:
        action = RetryAction.QUARANTINE if failure_class is FailureClass.RETRYABLE_EXTERNAL else RetryAction.ESCALATE
        state = JobState.QUARANTINED if action is RetryAction.QUARANTINE else JobState.NEEDS_OPERATOR_REVIEW
        return RetryPlan(
            action,
            failure_class,
            state,
            0,
            invalidation,
            "Retry budget exhausted for stage '{}'.".format(failed_stage.value),
        )
    if failure_class is FailureClass.RETRYABLE_EXTERNAL:
        delay = policy.external_backoff_seconds[min(stage_attempt - 1, len(policy.external_backoff_seconds) - 1)]
        return RetryPlan(
            RetryAction.RETRY,
            failure_class,
            JobState.RETRY_WAITING,
            delay,
            invalidation,
            "Retry external failure after deterministic backoff.",
        )
    return RetryPlan(
        RetryAction.RETRY,
        failure_class,
        JobState.AUTO_REVISING,
        0,
        invalidation,
        "Regenerate only the failed stage and its dependents.",
    )
