from __future__ import annotations

import dataclasses

import pytest

from planner_generator.orchestration.dependency_graph import PipelineStage, invalidation_plan
from planner_generator.orchestration.lifecycle import InvalidTransitionError, transition_job
from planner_generator.orchestration.models import (
    ArtifactBinding,
    FailureCode,
    JobState,
    ProductJob,
)
from planner_generator.orchestration.retries import RetryAction, RetryPolicy, plan_retry


HASH_A = "a" * 64
HASH_B = "b" * 64


def _job(state: JobState = JobState.QUEUED, *, attempts: int = 1) -> ProductJob:
    return ProductJob(
        schema_version="1.0",
        job_id="job-one",
        candidate_id="candidate-one",
        product_id="product-one",
        revision=1,
        run_id="batch-one-candidate-one",
        state=state,
        attempt=attempts,
        total_revision_attempts=max(0, attempts - 1),
        stage_attempts={},
        artifacts=(
            ArtifactBinding("spec", PipelineStage.SPECIFICATION, "spec.json", HASH_A),
            ArtifactBinding("design", PipelineStage.DESIGN, "design.json", HASH_B),
        ),
        invalidated_artifact_ids=(),
        transitions=(),
        parent_job_id=None,
    )


def test_product_job_transitions_are_valid_immutable_and_hash_bound() -> None:
    queued = _job()
    specifying = transition_job(
        queued,
        JobState.SPECIFYING,
        timestamp="2026-08-03T10:00:00Z",
        input_hashes=(HASH_A,),
        output_hashes=(),
        subsystem_version="orchestrator-test.v1",
    )

    assert queued.state is JobState.QUEUED
    assert specifying.state is JobState.SPECIFYING
    assert specifying.transitions[-1].previous_state is JobState.QUEUED
    assert specifying.transitions[-1].next_state is JobState.SPECIFYING
    assert specifying.history_sha256 != queued.history_sha256
    with pytest.raises(dataclasses.FrozenInstanceError):
        specifying.state = JobState.BLOCKED  # type: ignore[misc]


def test_invalid_state_transition_fails() -> None:
    with pytest.raises(InvalidTransitionError):
        transition_job(
            _job(),
            JobState.RELEASE_VERIFIED,
            timestamp="2026-08-03T10:00:00Z",
            subsystem_version="orchestrator-test.v1",
        )


def test_hard_failures_cannot_be_retried_into_success() -> None:
    retry = plan_retry(
        _job(JobState.PRODUCT_QA),
        failure_code=FailureCode.MISSING_COMMERCIAL_LICENSE,
        failed_stage=PipelineStage.PRODUCT_QA,
        policy=RetryPolicy(maximum_revision_attempts_per_stage=3, maximum_total_attempts_per_product=8),
    )

    assert retry.action is RetryAction.BLOCK
    assert retry.next_state is JobState.BLOCKED
    assert retry.backoff_seconds == 0


def test_retry_budget_and_external_backoff_are_deterministic() -> None:
    policy = RetryPolicy(
        maximum_revision_attempts_per_stage=3,
        maximum_total_attempts_per_product=8,
        external_backoff_seconds=(5, 15, 60),
    )
    first = plan_retry(
        _job(JobState.CAMPAIGN_QA, attempts=1),
        failure_code=FailureCode.BROWSER_TIMEOUT,
        failed_stage=PipelineStage.CAMPAIGN,
        policy=policy,
        stage_attempt=1,
    )
    third = plan_retry(
        _job(JobState.CAMPAIGN_QA, attempts=3),
        failure_code=FailureCode.BROWSER_TIMEOUT,
        failed_stage=PipelineStage.CAMPAIGN,
        policy=policy,
        stage_attempt=3,
    )
    exhausted = plan_retry(
        _job(JobState.CAMPAIGN_QA, attempts=4),
        failure_code=FailureCode.BROWSER_TIMEOUT,
        failed_stage=PipelineStage.CAMPAIGN,
        policy=policy,
        stage_attempt=4,
    )

    assert (first.action, first.backoff_seconds) == (RetryAction.RETRY, 5)
    assert (third.action, third.backoff_seconds) == (RetryAction.RETRY, 60)
    assert exhausted.action is RetryAction.QUARANTINE


@pytest.mark.parametrize(
    ("failure", "restart", "invalidated"),
    [
        (
            FailureCode.PRINT_MARGIN_FAILURE,
            PipelineStage.COMPILATION,
            {
                PipelineStage.COMPILATION,
                PipelineStage.PRODUCT_QA,
                PipelineStage.CAMPAIGN,
                PipelineStage.COPY,
                PipelineStage.CAMPAIGN_QA,
                PipelineStage.RELEASE,
            },
        ),
        (
            FailureCode.WEAK_HERO,
            PipelineStage.CAMPAIGN,
            {
                PipelineStage.CAMPAIGN,
                PipelineStage.COPY,
                PipelineStage.CAMPAIGN_QA,
                PipelineStage.RELEASE,
            },
        ),
        (
            FailureCode.KEYWORD_STUFFED_TITLE,
            PipelineStage.COPY,
            {PipelineStage.COPY, PipelineStage.CAMPAIGN_QA, PipelineStage.RELEASE},
        ),
        (
            FailureCode.PRODUCT_SPECIFICATION_CONFLICT,
            PipelineStage.SPECIFICATION,
            set(PipelineStage),
        ),
    ],
)
def test_revision_invalidates_only_dependent_artifacts(failure, restart, invalidated) -> None:
    plan = invalidation_plan(failure)
    assert plan.restart_stage is restart
    assert set(plan.invalidated_stages) == invalidated
