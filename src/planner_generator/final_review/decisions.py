"""Hash-locked final review decisions and immutable product revisions."""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Dict, Optional

from planner_generator.campaign.io import atomic_write, confined_file_bytes
from planner_generator.orchestration.dependency_graph import PipelineStage
from planner_generator.orchestration.lifecycle import transition_job
from planner_generator.orchestration.models import JobState, ProductJob

from .release_summary import ReleaseReviewPackage, release_package_id


class ReviewDecision(str, Enum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    REQUEST_REVISION = "REQUEST_REVISION"


@dataclass(frozen=True)
class ReviewDecisionResult:
    job: ProductJob
    record_path: Path
    new_revision_job: Optional[ProductJob]


def record_review_decision(
    job: ProductJob,
    package: ReleaseReviewPackage,
    *,
    decision: ReviewDecision,
    reason: str,
    output_root: str | Path,
    timestamp: str,
    artifact_root: str | Path | None = None,
) -> ReviewDecisionResult:
    reviewable_states = {JobState.READY_FOR_FINAL_REVIEW, JobState.NEEDS_OPERATOR_REVIEW}
    if job.state not in reviewable_states:
        raise ValueError("Only jobs awaiting final review or operator review can receive a decision.")
    if package.job_id != job.job_id or package.job_history_sha256 != job.history_sha256:
        raise ValueError("Review package is stale or belongs to another job history.")
    if (
        package.product_id != job.product_id
        or package.package_id != release_package_id(job.product_id, job.revision)
        or package.revision_count != job.total_revision_attempts
    ):
        raise ValueError("Review package coordinates do not match the immutable product job.")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("Review decisions require a non-empty reason.")
    if decision is ReviewDecision.APPROVE and (
        job.state is not JobState.READY_FOR_FINAL_REVIEW or not package.production_ready
    ):
        raise ValueError("Only a production-ready release candidate can be approved.")
    if decision is ReviewDecision.APPROVE:
        _verify_approval_artifacts(job, package, artifact_root)
    states = {
        ReviewDecision.APPROVE: JobState.APPROVED,
        ReviewDecision.REJECT: JobState.REJECTED,
        ReviewDecision.REQUEST_REVISION: JobState.REVISION_REQUESTED,
    }
    updated = transition_job(
        job,
        states[decision],
        timestamp=timestamp,
        input_hashes=(package.package_sha256,),
        qa_decision="PASS" if decision is ReviewDecision.APPROVE else None,
        selected_remediation=reason.strip() if decision is ReviewDecision.REQUEST_REVISION else None,
        subsystem_version="review-decisions.v1",
    )
    new_revision = _new_revision(updated) if decision is ReviewDecision.REQUEST_REVISION else None
    payload: Dict[str, Any] = {
        "schema_version": "1.0",
        "decision": decision.value,
        "reason": " ".join(reason.split()),
        "timestamp": timestamp,
        "job_id": job.job_id,
        "job_history_sha256": job.history_sha256,
        "package_id": package.package_id,
        "package_sha256": package.package_sha256,
        "resulting_state": updated.state.value,
        "new_revision_job_id": new_revision.job_id if new_revision else None,
    }
    destination = (
        Path(output_root)
        / job.product_id
        / "revision-{}".format(job.revision)
        / "decisions"
        / "{}-{}.json".format(timestamp.replace(":", "").replace("-", ""), decision.value.lower())
    )
    content = (json.dumps(payload, sort_keys=True, indent=2) + "\n").encode("utf-8")
    atomic_write(destination, content)
    return ReviewDecisionResult(job=updated, record_path=destination, new_revision_job=new_revision)


_REQUIRED_APPROVAL_STAGES = {
    "hero": PipelineStage.CAMPAIGN,
    "carousel-sheet": PipelineStage.CAMPAIGN,
    "product-sheet": PipelineStage.PRODUCT_QA,
    "product-qa": PipelineStage.PRODUCT_QA,
    "visual-qa": PipelineStage.CAMPAIGN_QA,
    "copy-qa": PipelineStage.CAMPAIGN_QA,
    "asset-license": PipelineStage.CAMPAIGN_QA,
    "claim-evidence": PipelineStage.CAMPAIGN_QA,
    "release": PipelineStage.RELEASE,
}


def _verify_approval_artifacts(
    job: ProductJob,
    package: ReleaseReviewPackage,
    artifact_root: str | Path | None,
) -> None:
    if artifact_root is None:
        raise ValueError("Approval requires an explicit artifact root.")
    semantic_ids = {
        "hero": package.hero_artifact_id,
        "carousel-sheet": package.carousel_contact_sheet_artifact_id,
        "product-sheet": package.product_contact_sheet_artifact_id,
        "release": package.release_candidate_artifact_id,
    }
    if any(actual != expected for expected, actual in semantic_ids.items()):
        raise ValueError("Approval package semantic artifact fields do not match their required roles.")
    identifiers = (
        package.hero_artifact_id,
        package.carousel_contact_sheet_artifact_id,
        package.product_contact_sheet_artifact_id,
        package.release_candidate_artifact_id,
        *package.required_report_artifact_ids,
    )
    if any(identifier is None for identifier in identifiers):
        raise ValueError("Approval requires every review artifact identifier.")
    required_ids = tuple(identifier for identifier in identifiers if identifier is not None)
    if set(_REQUIRED_APPROVAL_STAGES).difference(required_ids):
        raise ValueError("Approval package is missing required artifact evidence.")
    active = {artifact.artifact_id: artifact for artifact in job.artifacts}
    for artifact_id in required_ids:
        artifact = active.get(artifact_id)
        if artifact is None or artifact_id in job.invalidated_artifact_ids:
            raise ValueError("Approval artifact '{}' is missing, inactive, or invalidated.".format(artifact_id))
        expected_stage = _REQUIRED_APPROVAL_STAGES.get(artifact_id)
        if expected_stage is not None and artifact.stage is not expected_stage:
            raise ValueError("Approval artifact '{}' has the wrong stage binding.".format(artifact_id))
        try:
            confined_file_bytes(
                artifact_root,
                artifact.relative_path,
                expected_sha256=artifact.sha256,
                max_bytes=256 * 1024 * 1024,
            )
        except ValueError as error:
            raise ValueError("Approval artifact '{}' failed exact file verification.".format(artifact_id)) from error


def _new_revision(previous: ProductJob) -> ProductJob:
    revision = previous.revision + 1
    suffix = "-r{}".format(revision)
    base_job_id = previous.job_id[: 64 - len(suffix)]
    base_run_id = previous.run_id[: 64 - len(suffix)]
    return ProductJob(
        schema_version="1.0",
        job_id=base_job_id + suffix,
        candidate_id=previous.candidate_id,
        product_id=previous.product_id,
        revision=revision,
        run_id=base_run_id + suffix,
        state=JobState.QUEUED,
        attempt=1,
        total_revision_attempts=0,
        stage_attempts={},
        artifacts=(),
        invalidated_artifact_ids=(),
        transitions=(),
        parent_job_id=previous.job_id,
    )
