"""Deterministic multi-job scheduling, selective retries, resume, and review projection."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Dict, Mapping, Optional, Protocol, Sequence, Tuple

from planner_generator.campaign.io import sha256_bytes
from planner_generator.observability.metrics import build_operational_metrics
from planner_generator.opportunities.deduplication import duplicate_product_ids
from planner_generator.opportunities.models import OpportunityCandidate
from planner_generator.opportunities.scoring import OpportunityScoringPolicy
from planner_generator.opportunities.scoring import score_candidate
from planner_generator.opportunities.selection import OpportunitySelection, select_opportunities
from planner_generator.product_specification.validation import (
    require_object_fields,
    validate_identifier,
)
from planner_generator.final_review.release_inbox import build_release_inbox
from planner_generator.final_review.release_summary import ReleaseReviewPackage, release_package_id

from .concurrency import ResourceLimiter, run_concurrently
from .dependency_graph import EXECUTION_STAGES, PipelineStage
from .lifecycle import transition_job
from .models import ArtifactBinding, FailureCode, JobState, ProductJob
from .paths import OrchestrationRunPaths
from .queue import load_job_history, load_json_object, write_job_history, write_json
from .retries import FailureClass, RetryAction, RetryPolicy, plan_retry
from .revision import apply_invalidation


Clock = Callable[[], str]


def utc_clock() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


@dataclass(frozen=True)
class DailyProductionPolicy:
    scoring: OpportunityScoringPolicy
    maximum_concurrent_jobs: int
    maximum_revision_attempts_per_stage: int
    maximum_total_attempts_per_product: int
    minimum_release_score_basis_points: int
    external_backoff_seconds: Tuple[int, ...]
    automatic_external_retry: bool
    rate_limits: Optional[Mapping[str, int]] = None
    schema_version: str = "1.0"

    def __post_init__(self) -> None:
        if self.schema_version != "1.0":
            raise ValueError("Unsupported daily production policy schema_version.")
        if not isinstance(self.scoring, OpportunityScoringPolicy):
            raise TypeError("scoring must be an OpportunityScoringPolicy.")
        if (
            isinstance(self.maximum_concurrent_jobs, bool)
            or not isinstance(self.maximum_concurrent_jobs, int)
            or not 1 <= self.maximum_concurrent_jobs <= 32
        ):
            raise ValueError("maximum_concurrent_jobs must be an integer from 1 through 32.")
        retry_policy = RetryPolicy(
            self.maximum_revision_attempts_per_stage,
            self.maximum_total_attempts_per_product,
            tuple(self.external_backoff_seconds),
        )
        object.__setattr__(self, "external_backoff_seconds", retry_policy.external_backoff_seconds)
        if (
            isinstance(self.minimum_release_score_basis_points, bool)
            or not isinstance(self.minimum_release_score_basis_points, int)
            or not 0 <= self.minimum_release_score_basis_points <= 10000
        ):
            raise ValueError("minimum_release_score_basis_points must be from 0 through 10000.")
        if not isinstance(self.automatic_external_retry, bool):
            raise TypeError("automatic_external_retry must be boolean.")
        limits = dict(self.rate_limits or {})
        if any(
            not isinstance(key, str)
            or isinstance(value, bool)
            or not isinstance(value, int)
            or value < 1
            for key, value in limits.items()
        ):
            raise ValueError("rate_limits must map names to positive integers.")
        object.__setattr__(self, "rate_limits", MappingProxyType(dict(sorted(limits.items()))))

    @property
    def retry_policy(self) -> RetryPolicy:
        return RetryPolicy(
            self.maximum_revision_attempts_per_stage,
            self.maximum_total_attempts_per_product,
            self.external_backoff_seconds,
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DailyProductionPolicy":
        require_object_fields(
            data,
            (
                "schema_version", "opportunity_scoring", "maximum_concurrent_jobs",
                "maximum_revision_attempts_per_stage", "maximum_total_attempts_per_product",
                "minimum_release_score_basis_points", "external_backoff_seconds",
                "automatic_external_retry", "rate_limits",
            ),
            label="daily production policy",
        )
        return cls(
            schema_version=data["schema_version"],
            scoring=OpportunityScoringPolicy.from_dict(data["opportunity_scoring"]),
            maximum_concurrent_jobs=data["maximum_concurrent_jobs"],
            maximum_revision_attempts_per_stage=data["maximum_revision_attempts_per_stage"],
            maximum_total_attempts_per_product=data["maximum_total_attempts_per_product"],
            minimum_release_score_basis_points=data["minimum_release_score_basis_points"],
            external_backoff_seconds=tuple(data["external_backoff_seconds"]),
            automatic_external_retry=data["automatic_external_retry"],
            rate_limits=data["rate_limits"],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "opportunity_scoring": self.scoring.to_dict(),
            "maximum_concurrent_jobs": self.maximum_concurrent_jobs,
            "maximum_revision_attempts_per_stage": self.maximum_revision_attempts_per_stage,
            "maximum_total_attempts_per_product": self.maximum_total_attempts_per_product,
            "minimum_release_score_basis_points": self.minimum_release_score_basis_points,
            "external_backoff_seconds": list(self.external_backoff_seconds),
            "automatic_external_retry": self.automatic_external_retry,
            "rate_limits": dict(self.rate_limits or {}),
        }


@dataclass(frozen=True)
class StageRequest:
    candidate: OpportunityCandidate
    job_id: str
    run_id: str
    stage: PipelineStage
    attempt: int
    stage_attempt: int
    job_root: Path
    stage_output_root: Path
    upstream_artifacts: Tuple[ArtifactBinding, ...]


@dataclass(frozen=True)
class StageExecution:
    stage: PipelineStage
    artifacts: Tuple[ArtifactBinding, ...]
    qa_decision: str
    qa_score_basis_points: int
    production_ready: bool
    metadata: Mapping[str, Any]

    def __post_init__(self) -> None:
        if not isinstance(self.stage, PipelineStage):
            raise TypeError("stage must be a PipelineStage.")
        artifacts = tuple(self.artifacts)
        if any(not isinstance(item, ArtifactBinding) for item in artifacts):
            raise TypeError("artifacts must contain ArtifactBinding values.")
        object.__setattr__(self, "artifacts", artifacts)
        if self.qa_decision not in {"PASS", "REVISE", "ESCALATE", "BLOCK"}:
            raise ValueError("qa_decision is invalid.")
        if (
            isinstance(self.qa_score_basis_points, bool)
            or not isinstance(self.qa_score_basis_points, int)
            or not 0 <= self.qa_score_basis_points <= 10000
        ):
            raise ValueError("qa_score_basis_points must be from 0 through 10000.")
        if not isinstance(self.production_ready, bool):
            raise TypeError("production_ready must be boolean.")
        if not isinstance(self.metadata, Mapping):
            raise TypeError("metadata must be a mapping.")
        object.__setattr__(self, "metadata", MappingProxyType(dict(self.metadata)))


class StageFailure(RuntimeError):
    def __init__(self, failure_code: FailureCode, message: str) -> None:
        super().__init__(message)
        self.failure_code = failure_code


class StageRunner(Protocol):
    subsystem_version: str

    def execute_stage(self, request: StageRequest) -> StageExecution:
        ...


@dataclass(frozen=True)
class ScheduledJobResult:
    job_id: str
    product_id: str
    state: JobState
    total_revision_attempts: int
    run_root: str
    history_path: str
    review_package_path: Optional[str]
    history_sha256: str

    def to_dict(self, *, output_root: Path) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "product_id": self.product_id,
            "state": self.state.value,
            "total_revision_attempts": self.total_revision_attempts,
            "run_root": Path(self.run_root).relative_to(output_root).as_posix(),
            "history_path": Path(self.history_path).relative_to(output_root).as_posix(),
            "review_package_path": (
                Path(self.review_package_path).relative_to(output_root).as_posix()
                if self.review_package_path
                else None
            ),
            "history_sha256": self.history_sha256,
        }


@dataclass(frozen=True)
class BatchRunResult:
    batch_id: str
    jobs: Tuple[ScheduledJobResult, ...]
    selection: OpportunitySelection
    batch_manifest_path: Path
    queue_snapshot_path: Path
    inbox_path: Path
    metrics_path: Path


START_STATE = {
    PipelineStage.SPECIFICATION: JobState.SPECIFYING,
    PipelineStage.DESIGN: JobState.DESIGNING,
    PipelineStage.COMPILATION: JobState.COMPILING,
    PipelineStage.PRODUCT_QA: JobState.PRODUCT_QA,
    PipelineStage.CAMPAIGN: JobState.CAMPAIGN_GENERATING,
    PipelineStage.COPY: JobState.CAMPAIGN_QA,
    PipelineStage.CAMPAIGN_QA: JobState.CAMPAIGN_QA,
    PipelineStage.RELEASE: JobState.RELEASE_VERIFIED,
}
SUCCESS_STATE = {
    PipelineStage.SPECIFICATION: JobState.SPECIFIED,
    PipelineStage.DESIGN: JobState.DESIGN_SELECTED,
    PipelineStage.COMPILATION: JobState.PRODUCT_QA,
    PipelineStage.PRODUCT_QA: JobState.PRODUCT_VERIFIED,
    PipelineStage.CAMPAIGN: JobState.CAMPAIGN_QA,
    PipelineStage.CAMPAIGN_QA: JobState.RELEASE_VERIFIED,
}
REQUIRED_PRODUCTION_ARTIFACT_IDS = frozenset(
    {
        "hero",
        "carousel-sheet",
        "product-sheet",
        "product-qa",
        "visual-qa",
        "copy-qa",
        "asset-license",
        "claim-evidence",
        "release",
    }
)
STAGE_RESOURCES = {
    PipelineStage.SPECIFICATION: "reference_source",
    PipelineStage.DESIGN: "ai",
    PipelineStage.CAMPAIGN: "browser",
    PipelineStage.RELEASE: "etsy",
}


class ProductionScheduler:
    def __init__(self, *, policy: DailyProductionPolicy, runner: StageRunner, clock: Clock = utc_clock) -> None:
        self.policy = policy
        self.runner = runner
        self.clock = clock
        self.resource_limiter = ResourceLimiter(self.policy.rate_limits or {})
        validate_identifier(runner.subsystem_version, "runner.subsystem_version")

    def run_batch(
        self,
        candidates: Sequence[OpportunityCandidate],
        *,
        output_root: str | Path,
        batch_id: str,
        resume: bool = False,
    ) -> BatchRunResult:
        validate_identifier(batch_id, "batch_id")
        candidate_values = tuple(candidates)
        duplicates = duplicate_product_ids(candidate_values)
        if duplicates:
            raise ValueError("Duplicate product IDs cannot share a batch: {}.".format(", ".join(duplicates)))
        selection = select_opportunities(candidate_values, self.policy.scoring)
        root = Path(output_root).resolve()
        batch_root = root / "batches" / batch_id
        batch_root.mkdir(parents=True, exist_ok=True)
        work = tuple(item.candidate for item in selection.selected)
        if resume:
            work = tuple(
                sorted(
                    work,
                    key=lambda candidate: (
                        not _history_exists(root, batch_id, candidate),
                        candidate.candidate_id,
                    ),
                )
            )
        results = run_concurrently(
            work,
            lambda candidate: self._run_job(candidate, root, batch_id, resume=resume),
            maximum_workers=self.policy.maximum_concurrent_jobs,
        )
        jobs = tuple(sorted((item[0] for item in results), key=lambda item: item.product_id))
        packages = tuple(item[1] for item in results if item[1] is not None)
        queue_path = write_json(
            batch_root / "queue" / "queue-snapshot.json",
            {
                "schema_version": "1.0",
                "batch_id": batch_id,
                "selection": selection.to_dict(),
                "jobs": [item.to_dict(output_root=root) for item in jobs],
            },
        )
        inbox = build_release_inbox(batch_id, packages)
        inbox_path = write_json(batch_root / "review" / "final-review-inbox.json", inbox.to_dict())
        metrics = build_operational_metrics(
            tuple(load_job_history(item.history_path) for item in jobs),
            evaluated_count=len(candidate_values),
            selected_count=len(selection.selected),
            template_ids=tuple(
                template_id for candidate in work for template_id in candidate.production_template_ids
            ),
            asset_ids=tuple(asset_id for candidate in work for asset_id in candidate.asset_ids),
            estimated_generation_cost_micros=sum(item.estimated_generation_cost_micros for item in work),
            opportunity_rejected_count=len(selection.rejected),
            template_ids_by_product={
                candidate.product_id: candidate.production_template_ids for candidate in work
            },
            product_family_by_product={
                candidate.product_id: candidate.product_family for candidate in work
            },
            qa_score_by_product={
                package.product_id: package.overall_qa_score_basis_points for package in packages
            },
        )
        metrics_path = write_json(batch_root / "observability" / "metrics.json", metrics.to_dict())
        manifest = {
            "schema_version": "1.0",
            "batch_id": batch_id,
            "evaluated_count": len(candidate_values),
            "selected_count": len(selection.selected),
            "rejected_count": len(selection.rejected),
            "jobs": [item.to_dict(output_root=root) for item in jobs],
            "queue_snapshot": queue_path.relative_to(root).as_posix(),
            "final_review_inbox": inbox_path.relative_to(root).as_posix(),
            "operational_metrics": metrics_path.relative_to(root).as_posix(),
            "publication_performed": False,
        }
        manifest_path = write_json(batch_root / "batch-manifest.json", manifest)
        return BatchRunResult(
            batch_id=batch_id,
            jobs=jobs,
            selection=selection,
            batch_manifest_path=manifest_path,
            queue_snapshot_path=queue_path,
            inbox_path=inbox_path,
            metrics_path=metrics_path,
        )

    def _run_job(
        self,
        candidate: OpportunityCandidate,
        output_root: Path,
        batch_id: str,
        *,
        resume: bool,
        existing_job: Optional[ProductJob] = None,
        explicit_history_path: Optional[Path] = None,
    ) -> Tuple[ScheduledJobResult, Optional[ReleaseReviewPackage]]:
        revision = existing_job.revision if existing_job is not None else 1
        run_id = existing_job.run_id if existing_job is not None else _coordinate_id(batch_id, candidate.candidate_id)
        paths = OrchestrationRunPaths(output_root, candidate.product_id, revision, run_id)
        paths.prepare_run_root()
        if explicit_history_path is not None and explicit_history_path.resolve() != paths.history_path.resolve():
            raise ValueError("Explicit revision history path does not match its immutable job coordinates.")
        if existing_job is not None:
            job = existing_job
        elif resume and paths.history_path.is_file():
            job = load_job_history(paths.history_path)
            if job.candidate_id != candidate.candidate_id or job.product_id != candidate.product_id:
                raise ValueError("Persisted job history does not match the requested opportunity.")
        else:
            job = ProductJob(
                schema_version="1.0",
                job_id=_coordinate_id("job", batch_id, candidate.candidate_id),
                candidate_id=candidate.candidate_id,
                product_id=candidate.product_id,
                revision=1,
                run_id=paths.run_id,
                state=JobState.QUEUED,
                attempt=1,
                total_revision_attempts=0,
                stage_attempts={},
                artifacts=(),
                invalidated_artifact_ids=(),
                transitions=(),
                parent_job_id=None,
            )
            write_job_history(paths.history_path, job)
        metadata: Dict[str, Any] = {}
        score = 0
        if job.state in {
            JobState.READY_FOR_FINAL_REVIEW,
            JobState.NEEDS_OPERATOR_REVIEW,
            JobState.BLOCKED,
            JobState.QUARANTINED,
            JobState.CANCELLED,
            JobState.APPROVED,
            JobState.REJECTED,
            JobState.REVISION_REQUESTED,
        }:
            return self._finish(candidate, job, paths, metadata, score)
        index = _resume_stage_index(job)
        while index < len(EXECUTION_STAGES):
            stage = EXECUTION_STAGES[index]
            if job.state in {JobState.AUTO_REVISING, JobState.RETRY_WAITING}:
                start_state = START_STATE.get(stage)
                if start_state is not None:
                    job = transition_job(
                        job,
                        start_state,
                        timestamp=self.clock(),
                        input_hashes=tuple(item.sha256 for item in job.artifacts),
                        selected_remediation="Resume explicit stage '{}'.".format(stage.value),
                        subsystem_version=self.runner.subsystem_version,
                    )
                    write_job_history(paths.history_path, job)
            elif stage in START_STATE and job.state is not START_STATE[stage]:
                job = transition_job(
                    job,
                    START_STATE[stage],
                    timestamp=self.clock(),
                    input_hashes=tuple(item.sha256 for item in job.artifacts),
                    subsystem_version=self.runner.subsystem_version,
                )
                write_job_history(paths.history_path, job)
            attempts = dict(job.stage_attempts)
            stage_attempt = attempts.get(stage.value, 0) + 1
            attempts[stage.value] = stage_attempt
            job = replace(job, stage_attempts=attempts)
            write_job_history(paths.history_path, job)
            request = StageRequest(
                candidate=candidate,
                job_id=job.job_id,
                run_id=job.run_id,
                stage=stage,
                attempt=job.attempt,
                stage_attempt=stage_attempt,
                job_root=paths.run_root,
                stage_output_root=paths.attempt_stage_root(job.attempt, stage.value),
                upstream_artifacts=job.artifacts,
            )
            try:
                with self.resource_limiter.acquire(STAGE_RESOURCES.get(stage)):
                    execution = self.runner.execute_stage(request)
                self._validate_execution(execution, request)
                if execution.qa_decision != "PASS":
                    raise StageFailure(_decision_failure(stage, execution.qa_decision), "Stage did not pass QA.")
                if stage is PipelineStage.RELEASE and execution.production_ready:
                    if execution.qa_score_basis_points < self.policy.minimum_release_score_basis_points:
                        raise StageFailure(FailureCode.LOW_VISUAL_CONFIDENCE, "Release score is below policy.")
                job = replace(job, artifacts=(*job.artifacts, *execution.artifacts))
                metadata.update(execution.metadata)
                score = execution.qa_score_basis_points
                if stage is PipelineStage.RELEASE:
                    if not execution.production_ready:
                        raise StageFailure(
                            FailureCode.MISSING_PHASE4_VERIFIED_PRODUCT,
                            "Fixture handoff cannot become a production release candidate.",
                        )
                    missing = REQUIRED_PRODUCTION_ARTIFACT_IDS.difference(
                        artifact.artifact_id for artifact in job.artifacts
                    )
                    if missing:
                        raise StageFailure(
                            FailureCode.INVALID_CUSTOMER_FILES,
                            "Production release is missing required review artifacts: {}.".format(", ".join(sorted(missing))),
                        )
                    job = transition_job(
                        job,
                        JobState.READY_FOR_FINAL_REVIEW,
                        timestamp=self.clock(),
                        output_hashes=tuple(item.sha256 for item in execution.artifacts),
                        qa_decision="PASS",
                        subsystem_version=self.runner.subsystem_version,
                    )
                elif stage in SUCCESS_STATE:
                    job = transition_job(
                        job,
                        SUCCESS_STATE[stage],
                        timestamp=self.clock(),
                        output_hashes=tuple(item.sha256 for item in execution.artifacts),
                        qa_decision=execution.qa_decision,
                        subsystem_version=self.runner.subsystem_version,
                    )
                write_job_history(paths.history_path, job)
                index += 1
            except StageFailure as error:
                retry = plan_retry(
                    job,
                    failure_code=error.failure_code,
                    failed_stage=stage,
                    policy=self.policy.retry_policy,
                    stage_attempt=stage_attempt,
                )
                job = transition_job(
                    job,
                    retry.next_state,
                    timestamp=self.clock(),
                    input_hashes=tuple(item.sha256 for item in job.artifacts),
                    qa_decision=(
                        "REVISE" if retry.action is RetryAction.RETRY else
                        "BLOCK" if retry.action is RetryAction.BLOCK else "ESCALATE"
                    ),
                    failure_code=error.failure_code,
                    selected_remediation=retry.remediation,
                    subsystem_version=self.runner.subsystem_version,
                )
                if retry.action is RetryAction.RETRY:
                    job = apply_invalidation(job, retry.invalidation)
                write_job_history(paths.history_path, job)
                if retry.action is not RetryAction.RETRY:
                    break
                if retry.failure_class is FailureClass.RETRYABLE_EXTERNAL and not self.policy.automatic_external_retry:
                    break
                index = EXECUTION_STAGES.index(retry.invalidation.restart_stage)
        return self._finish(candidate, job, paths, metadata, score)

    def run_revision_job(
        self,
        candidate: OpportunityCandidate,
        *,
        history_path: str | Path,
        parent_history_path: str | Path,
        output_root: str | Path,
    ) -> Tuple[ScheduledJobResult, Optional[ReleaseReviewPackage]]:
        """Run one explicitly addressed immutable revision; never discover a latest job."""
        source = Path(history_path)
        job = load_job_history(source)
        parent = load_job_history(parent_history_path)
        if job.candidate_id != candidate.candidate_id or job.product_id != candidate.product_id:
            raise ValueError("Revision history does not match the requested opportunity.")
        if not score_candidate(candidate, self.policy.scoring).eligible:
            raise ValueError("Revision opportunity no longer passes configured eligibility gates.")
        if (
            job.state is not JobState.QUEUED
            or job.revision <= 1
            or parent.state is not JobState.REVISION_REQUESTED
            or job.parent_job_id != parent.job_id
            or parent.product_id != job.product_id
            or parent.candidate_id != job.candidate_id
            or parent.revision + 1 != job.revision
        ):
            raise ValueError("Revision history is not linked to a valid REVISION_REQUESTED parent job.")
        return self._run_job(
            candidate,
            Path(output_root).resolve(),
            job.run_id,
            resume=True,
            existing_job=job,
            explicit_history_path=source,
        )

    def _validate_execution(self, execution: StageExecution, request: StageRequest) -> None:
        if execution.stage is not request.stage:
            raise ValueError("Stage runner returned a receipt for a different stage.")
        for artifact in execution.artifacts:
            if artifact.stage is not request.stage:
                raise ValueError("Stage artifact has the wrong stage binding.")
            path = request.job_root / artifact.relative_path
            try:
                relative = path.relative_to(request.job_root)
            except ValueError as error:
                raise ValueError("Stage artifact escaped its explicit job root.") from error
            current = request.job_root
            for component in relative.parts:
                current = current / component
                if current.is_symlink():
                    raise ValueError("Stage artifact path cannot contain symlinks.")
            try:
                path.resolve().relative_to(request.job_root.resolve())
            except ValueError as error:
                raise ValueError("Stage artifact resolved outside its explicit job root.") from error
            if not path.is_file():
                raise ValueError("Stage artifact must be a regular non-symlink file.")
            if sha256_bytes(path.read_bytes()) != artifact.sha256:
                raise ValueError("Stage artifact hash does not match its receipt.")

    def _finish(
        self,
        candidate: OpportunityCandidate,
        job: ProductJob,
        paths: OrchestrationRunPaths,
        metadata: Mapping[str, Any],
        score: int,
    ) -> Tuple[ScheduledJobResult, Optional[ReleaseReviewPackage]]:
        write_job_history(paths.history_path, job)
        package = None
        package_path = None
        if job.state in {JobState.READY_FOR_FINAL_REVIEW, JobState.NEEDS_OPERATOR_REVIEW}:
            if paths.review_package_path.is_file():
                package = ReleaseReviewPackage.from_dict(load_json_object(paths.review_package_path))
                if package.job_id != job.job_id or package.job_history_sha256 != job.history_sha256:
                    raise ValueError("Persisted review package does not match its immutable job history.")
                package_path = paths.review_package_path
            else:
                package = _build_review_package(candidate, job, metadata, score)
                package_path = write_json(paths.review_package_path, package.to_dict())
        return (
            ScheduledJobResult(
                job_id=job.job_id,
                product_id=job.product_id,
                state=job.state,
                total_revision_attempts=job.total_revision_attempts,
                run_root=str(paths.run_root),
                history_path=str(paths.history_path),
                review_package_path=str(package_path) if package_path else None,
                history_sha256=job.history_sha256,
            ),
            package,
        )


def _coordinate_id(*parts: str) -> str:
    raw = "-".join(parts)
    normalized = "".join(character if character.isalnum() or character in "._-" else "-" for character in raw.lower())
    normalized = normalized.strip("-.") or "job"
    if len(normalized) <= 64:
        return validate_identifier(normalized, "coordinate")
    digest = sha256_bytes(normalized.encode("utf-8"))[:12]
    return validate_identifier("{}-{}".format(normalized[:51].rstrip("-."), digest), "coordinate")


def _history_exists(output_root: Path, batch_id: str, candidate: OpportunityCandidate) -> bool:
    paths = OrchestrationRunPaths(
        output_root,
        candidate.product_id,
        1,
        _coordinate_id(batch_id, candidate.candidate_id),
    )
    return paths.history_path.is_file()


def _resume_stage_index(job: ProductJob) -> int:
    active = {artifact.stage for artifact in job.artifacts}
    for index, stage in enumerate(EXECUTION_STAGES):
        if stage not in active:
            return index
    return len(EXECUTION_STAGES)


def _decision_failure(stage: PipelineStage, decision: str) -> FailureCode:
    if decision == "BLOCK":
        return FailureCode.INVALID_CUSTOMER_FILES
    if stage in {PipelineStage.CAMPAIGN, PipelineStage.CAMPAIGN_QA}:
        return FailureCode.LOW_VISUAL_CONFIDENCE
    return FailureCode.PROCESS_FAILURE


def _artifact_id(job: ProductJob, preferred: str, stage: PipelineStage) -> Optional[str]:
    for artifact in job.artifacts:
        if artifact.artifact_id == preferred:
            return artifact.artifact_id
    for artifact in job.artifacts:
        if artifact.stage is stage:
            return artifact.artifact_id
    return None


def _build_review_package(
    candidate: OpportunityCandidate,
    job: ProductJob,
    metadata: Mapping[str, Any],
    score: int,
) -> ReleaseReviewPackage:
    production = job.state is JobState.READY_FOR_FINAL_REVIEW
    report_ids = tuple(
        item
        for item in ("product-qa", "visual-qa", "copy-qa", "asset-license", "claim-evidence")
        if any(artifact.artifact_id == item for artifact in job.artifacts)
    )
    return ReleaseReviewPackage(
        schema_version="1.0",
        package_id=release_package_id(candidate.product_id, job.revision),
        package_kind="production_release_candidate" if production else "fixture_escalation",
        job_id=job.job_id,
        job_history_sha256=job.history_sha256,
        product_id=job.product_id,
        product_name=str(metadata.get("product_name") or candidate.product_id.replace("-", " ").title()),
        collection_id=candidate.collection_id,
        product_family=candidate.product_family,
        target_buyer=candidate.target_buyer,
        hero_artifact_id=_artifact_id(job, "hero", PipelineStage.CAMPAIGN),
        carousel_contact_sheet_artifact_id=_artifact_id(job, "carousel-sheet", PipelineStage.CAMPAIGN),
        product_contact_sheet_artifact_id=_artifact_id(job, "product-sheet", PipelineStage.PRODUCT_QA),
        included_formats=tuple(metadata.get("formats") or candidate.supported_format_ids),
        verified_claim_ids=tuple(metadata.get("claim_ids") or (("verified-stage-receipt",) if production else ())),
        page_count=int(metadata.get("page_count") or 0),
        file_count=len(job.artifacts),
        price_minor_units=int(metadata.get("price_minor_units") or 0),
        currency=str(metadata.get("currency") or "USD"),
        overall_qa_score_basis_points=score,
        warning_codes=() if production else (FailureCode.MISSING_PHASE4_VERIFIED_PRODUCT.value,),
        revision_count=job.total_revision_attempts,
        release_candidate_artifact_id=_artifact_id(job, "release", PipelineStage.RELEASE),
        required_report_artifact_ids=report_ids,
        production_ready=production,
    )
