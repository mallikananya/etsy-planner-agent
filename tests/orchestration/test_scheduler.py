from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from threading import Lock

import pytest

from planner_generator.campaign.io import sha256_bytes
from planner_generator.orchestration.dependency_graph import PipelineStage
from planner_generator.orchestration.foundation_runner import FoundationFixtureRunner
from planner_generator.orchestration.models import ArtifactBinding, FailureCode, JobState
from planner_generator.orchestration.scheduler import (
    DailyProductionPolicy,
    ProductionScheduler,
    StageExecution,
    StageFailure,
    StageRequest,
)

from .helpers import FailOnceRunner, SuccessfulRunner, candidate, scoring_policy


def _policy(*, concurrent: int = 2, automatic_external_retry: bool = True) -> DailyProductionPolicy:
    return DailyProductionPolicy(
        scoring=scoring_policy(),
        maximum_concurrent_jobs=concurrent,
        maximum_revision_attempts_per_stage=3,
        maximum_total_attempts_per_product=8,
        minimum_release_score_basis_points=8500,
        external_backoff_seconds=(1, 2, 4),
        automatic_external_retry=automatic_external_retry,
    )


def test_orchestration_public_scheduler_exports_are_lazy_and_stable() -> None:
    import planner_generator.orchestration as orchestration

    assert orchestration.DailyProductionPolicy is DailyProductionPolicy
    assert orchestration.ProductionScheduler is ProductionScheduler
    with pytest.raises(AttributeError):
        getattr(orchestration, "unknown_export")


def test_independent_jobs_run_concurrently_without_sharing_outputs(tmp_path: Path) -> None:
    runner = SuccessfulRunner(delay=0.01)
    result = ProductionScheduler(policy=_policy(concurrent=2), runner=runner).run_batch(
        (candidate("product-a"), candidate("product-b"), candidate("product-c")),
        output_root=tmp_path,
        batch_id="batch-concurrent",
    )

    assert runner.maximum_active == 2
    assert len(runner.roots) == 3
    assert len({job.run_root for job in result.jobs}) == 3
    assert all(job.state is JobState.READY_FOR_FINAL_REVIEW for job in result.jobs)
    for job in result.jobs:
        assert Path(job.history_path).is_file()
        assert Path(job.review_package_path).is_file()
        assert job.product_id in Path(job.history_path).parts


def test_named_external_resource_limits_are_respected(tmp_path: Path) -> None:
    class CampaignTrackingRunner(SuccessfulRunner):
        def __init__(self) -> None:
            super().__init__(delay=0.01)
            self.campaign_active = 0
            self.maximum_campaign_active = 0
            self.campaign_lock = Lock()

        def execute_stage(self, request: StageRequest) -> StageExecution:
            if request.stage is not PipelineStage.CAMPAIGN:
                return super().execute_stage(request)
            with self.campaign_lock:
                self.campaign_active += 1
                self.maximum_campaign_active = max(self.maximum_campaign_active, self.campaign_active)
            try:
                return super().execute_stage(request)
            finally:
                with self.campaign_lock:
                    self.campaign_active -= 1

    runner = CampaignTrackingRunner()
    policy = dataclasses.replace(_policy(concurrent=3), rate_limits={"browser": 1})
    ProductionScheduler(policy=policy, runner=runner).run_batch(
        (candidate("rate-a"), candidate("rate-b"), candidate("rate-c")),
        output_root=tmp_path,
        batch_id="batch-rate-limit",
    )

    assert runner.maximum_campaign_active == 1


def test_stage_receipts_cannot_follow_symlinks_into_another_run(tmp_path: Path) -> None:
    class SymlinkRunner(SuccessfulRunner):
        def execute_stage(self, request: StageRequest) -> StageExecution:
            outside = request.job_root.parent / "other-run-data"
            outside.mkdir(parents=True, exist_ok=True)
            content = b"not this job\n"
            (outside / "stolen.json").write_bytes(content)
            request.stage_output_root.parent.mkdir(parents=True, exist_ok=True)
            request.stage_output_root.symlink_to(outside, target_is_directory=True)
            artifact = ArtifactBinding(
                artifact_id="stolen",
                stage=request.stage,
                relative_path=(request.stage_output_root / "stolen.json").relative_to(request.job_root).as_posix(),
                sha256=sha256_bytes(content),
            )
            return StageExecution(request.stage, (artifact,), "PASS", 9000, False, {})

    with pytest.raises(ValueError, match="symlink"):
        ProductionScheduler(policy=_policy(), runner=SymlinkRunner()).run_batch(
            (candidate("symlink-escape"),),
            output_root=tmp_path,
            batch_id="batch-symlink",
        )


def test_foundation_runner_rejects_manifest_paths_with_intermediate_symlinks(tmp_path: Path) -> None:
    repository_root = tmp_path / "repository"
    repository_root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "verified.json").write_text("{}\n", encoding="utf-8")
    (repository_root / "linked").symlink_to(outside, target_is_directory=True)
    request = StageRequest(
        candidate=candidate("manifest-symlink", manifest="linked/verified.json"),
        job_id="job-manifest-symlink",
        run_id="run-manifest-symlink",
        stage=PipelineStage.SPECIFICATION,
        attempt=1,
        stage_attempt=1,
        job_root=tmp_path / "run",
        stage_output_root=tmp_path / "run" / "specification",
        upstream_artifacts=(),
    )

    with pytest.raises(StageFailure, match="symlink"):
        FoundationFixtureRunner(repository_root).execute_stage(request)


def test_known_failure_revises_only_from_responsible_stage_and_keeps_failed_run(tmp_path: Path) -> None:
    runner = FailOnceRunner(FailureCode.WEAK_HERO, PipelineStage.CAMPAIGN)
    result = ProductionScheduler(policy=_policy(), runner=runner).run_batch(
        (candidate("hero-retry"),),
        output_root=tmp_path,
        batch_id="batch-retry",
    )
    job = result.jobs[0]
    history = json.loads(Path(job.history_path).read_text(encoding="utf-8"))

    assert job.state is JobState.READY_FOR_FINAL_REVIEW
    assert job.total_revision_attempts == 1
    assert any(item["next_state"] == "AUTO_REVISING" for item in history["transitions"])
    assert tuple(Path(job.run_root).glob("attempts/attempt-001/campaign/*")) == ()
    assert tuple(Path(job.run_root).glob("attempts/attempt-002/campaign/*"))
    assert tuple(Path(job.run_root).glob("attempts/attempt-001/specification/*"))
    assert not tuple(Path(job.run_root).glob("attempts/attempt-002/specification/*"))


def test_hard_failure_blocks_without_retry(tmp_path: Path) -> None:
    runner = FailOnceRunner(FailureCode.MISSING_COMMERCIAL_LICENSE, PipelineStage.DESIGN)
    result = ProductionScheduler(policy=_policy(), runner=runner).run_batch(
        (candidate("license-block"),),
        output_root=tmp_path,
        batch_id="batch-block",
    )

    assert result.jobs[0].state is JobState.BLOCKED
    assert result.jobs[0].total_revision_attempts == 0
    assert result.jobs[0].review_package_path is None


def test_external_failure_persists_retry_waiting_and_resumes_safely(tmp_path: Path) -> None:
    paused = ProductionScheduler(
        policy=_policy(automatic_external_retry=False),
        runner=FailOnceRunner(FailureCode.BROWSER_TIMEOUT, PipelineStage.CAMPAIGN),
    ).run_batch(
        (candidate("resumable"),),
        output_root=tmp_path,
        batch_id="batch-resume",
    )
    assert paused.jobs[0].state is JobState.RETRY_WAITING

    resumed = ProductionScheduler(
        policy=_policy(automatic_external_retry=False),
        runner=SuccessfulRunner(),
    ).run_batch(
        (candidate("resumable"),),
        output_root=tmp_path,
        batch_id="batch-resume",
        resume=True,
    )

    assert resumed.jobs[0].state is JobState.READY_FOR_FINAL_REVIEW
    history = json.loads(Path(resumed.jobs[0].history_path).read_text(encoding="utf-8"))
    assert any(item["previous_state"] == "RETRY_WAITING" for item in history["transitions"])


@pytest.mark.parametrize(
    ("failure_code", "failed_stage"),
    [
        (FailureCode.KEYWORD_STUFFED_TITLE, PipelineStage.COPY),
        (FailureCode.ETSY_RATE_LIMIT, PipelineStage.RELEASE),
        (FailureCode.TEMPORARY_FILESYSTEM_FAILURE, PipelineStage.CAMPAIGN_QA),
    ],
)
def test_late_stage_retries_reenter_valid_state_and_replace_downstream_artifacts(
    tmp_path: Path,
    failure_code: FailureCode,
    failed_stage: PipelineStage,
) -> None:
    result = ProductionScheduler(policy=_policy(), runner=FailOnceRunner(failure_code, failed_stage)).run_batch(
        (candidate("late-retry-{}".format(failed_stage.value)),),
        output_root=tmp_path,
        batch_id="batch-late-retry",
    )

    assert result.jobs[0].state is JobState.READY_FOR_FINAL_REVIEW
    history = json.loads(Path(result.jobs[0].history_path).read_text(encoding="utf-8"))
    artifact_ids = [item["artifact_id"] for item in history["artifacts"]]
    assert len(artifact_ids) == len(set(artifact_ids))
    assert any(item["next_state"] in {"AUTO_REVISING", "RETRY_WAITING"} for item in history["transitions"])


def test_resume_preserves_existing_review_package_bytes(tmp_path: Path) -> None:
    runner = SuccessfulRunner()
    scheduler = ProductionScheduler(policy=_policy(), runner=runner)
    first = scheduler.run_batch(
        (candidate("immutable-review"),),
        output_root=tmp_path,
        batch_id="batch-immutable-review",
    )
    package_path = Path(first.jobs[0].review_package_path)
    original = package_path.read_bytes()
    executed_roots = len(runner.roots)

    resumed = scheduler.run_batch(
        (candidate("immutable-review"),),
        output_root=tmp_path,
        batch_id="batch-immutable-review",
        resume=True,
    )

    assert Path(resumed.jobs[0].review_package_path).read_bytes() == original
    assert len(runner.roots) == executed_roots


def test_explicit_revision_job_can_be_run_without_latest_discovery(tmp_path: Path) -> None:
    from planner_generator.final_review.decisions import ReviewDecision, record_review_decision
    from planner_generator.final_review.release_summary import ReleaseReviewPackage
    from planner_generator.orchestration.paths import OrchestrationRunPaths
    from planner_generator.orchestration.queue import load_job_history, write_job_history

    product = candidate("revision-run")
    first = ProductionScheduler(policy=_policy(), runner=SuccessfulRunner()).run_batch(
        (product,), output_root=tmp_path, batch_id="batch-revision-run"
    )
    job = load_job_history(first.jobs[0].history_path)
    package = ReleaseReviewPackage.from_dict(
        json.loads(Path(first.jobs[0].review_package_path).read_text(encoding="utf-8"))
    )
    decision = record_review_decision(
        job,
        package,
        decision=ReviewDecision.REQUEST_REVISION,
        reason="operator requested a new immutable revision",
        output_root=tmp_path / "decisions",
        timestamp="2026-08-03T12:00:00Z",
    )
    revision_job = decision.new_revision_job
    assert revision_job is not None
    write_job_history(first.jobs[0].history_path, decision.job)
    revision_paths = OrchestrationRunPaths(
        tmp_path, revision_job.product_id, revision_job.revision, revision_job.run_id
    )
    write_job_history(revision_paths.history_path, revision_job)

    result, _ = ProductionScheduler(policy=_policy(), runner=SuccessfulRunner()).run_revision_job(
        product,
        history_path=revision_paths.history_path,
        parent_history_path=first.jobs[0].history_path,
        output_root=tmp_path,
    )

    assert result.state is JobState.READY_FOR_FINAL_REVIEW
    assert "revision-2" in Path(result.history_path).parts


def test_explicit_revision_rechecks_opportunity_hard_gates(tmp_path: Path) -> None:
    import dataclasses as dc

    product = candidate("unsafe-revision")
    first = ProductionScheduler(policy=_policy(), runner=SuccessfulRunner()).run_batch(
        (product,), output_root=tmp_path, batch_id="batch-unsafe-revision"
    )
    from planner_generator.final_review.decisions import ReviewDecision, record_review_decision
    from planner_generator.final_review.release_summary import ReleaseReviewPackage
    from planner_generator.orchestration.paths import OrchestrationRunPaths
    from planner_generator.orchestration.queue import load_job_history, write_job_history

    parent = load_job_history(first.jobs[0].history_path)
    package = ReleaseReviewPackage.from_dict(
        json.loads(Path(first.jobs[0].review_package_path).read_text(encoding="utf-8"))
    )
    decision = record_review_decision(
        parent,
        package,
        decision=ReviewDecision.REQUEST_REVISION,
        reason="operator revision",
        output_root=tmp_path / "decisions",
        timestamp="2026-08-03T12:00:00Z",
    )
    assert decision.new_revision_job is not None
    write_job_history(first.jobs[0].history_path, decision.job)
    revision_paths = OrchestrationRunPaths(
        tmp_path,
        decision.new_revision_job.product_id,
        decision.new_revision_job.revision,
        decision.new_revision_job.run_id,
    )
    write_job_history(revision_paths.history_path, decision.new_revision_job)

    with pytest.raises(ValueError, match="eligibility"):
        ProductionScheduler(policy=_policy(), runner=SuccessfulRunner()).run_revision_job(
            dc.replace(product, legal_uncertainty=True),
            history_path=revision_paths.history_path,
            parent_history_path=first.jobs[0].history_path,
            output_root=tmp_path,
        )


def test_same_inputs_produce_deterministic_manifests(tmp_path: Path) -> None:
    clock = lambda: "2026-08-03T12:00:00Z"
    one = ProductionScheduler(policy=_policy(), runner=SuccessfulRunner(), clock=clock).run_batch(
        (candidate("deterministic"),),
        output_root=tmp_path / "one",
        batch_id="same-batch",
    )
    two = ProductionScheduler(policy=_policy(), runner=SuccessfulRunner(), clock=clock).run_batch(
        (candidate("deterministic"),),
        output_root=tmp_path / "two",
        batch_id="same-batch",
    )

    first = json.loads(Path(one.batch_manifest_path).read_text(encoding="utf-8"))
    second = json.loads(Path(two.batch_manifest_path).read_text(encoding="utf-8"))
    assert first == second
