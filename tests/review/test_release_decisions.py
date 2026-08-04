from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from planner_generator.campaign.io import sha256_bytes
from planner_generator.opportunities.models import OpportunityCandidate
from planner_generator.orchestration.dependency_graph import PipelineStage
from planner_generator.orchestration.models import ArtifactBinding, JobState, ProductJob
from planner_generator.final_review.decisions import ReviewDecision, record_review_decision
from planner_generator.final_review.release_summary import ReleaseReviewPackage

from tests.orchestration.helpers import candidate


def _ready_job(root: Path) -> ProductJob:
    artifact_stages = {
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
    artifacts = []
    for artifact_id, stage in artifact_stages.items():
        content = (artifact_id + "\n").encode("utf-8")
        path = root / "artifacts" / "{}.json".format(artifact_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        artifacts.append(
            ArtifactBinding(
                artifact_id,
                stage,
                path.relative_to(root).as_posix(),
                sha256_bytes(content),
            )
        )
    return ProductJob(
        schema_version="1.0",
        job_id="job-ready",
        candidate_id="review-product",
        product_id="review-product",
        revision=1,
        run_id="batch-review-product",
        state=JobState.READY_FOR_FINAL_REVIEW,
        attempt=1,
        total_revision_attempts=0,
        stage_attempts={stage.value: 1 for stage in PipelineStage},
        artifacts=tuple(artifacts),
        invalidated_artifact_ids=(),
        transitions=(),
        parent_job_id=None,
    )


def _package(candidate_value: OpportunityCandidate, job: ProductJob) -> ReleaseReviewPackage:
    return ReleaseReviewPackage(
        schema_version="1.0",
        package_id="review-product-r1",
        package_kind="production_release_candidate",
        job_id=job.job_id,
        job_history_sha256=job.history_sha256,
        product_id=job.product_id,
        product_name="Review Product",
        collection_id=candidate_value.collection_id,
        product_family=candidate_value.product_family,
        target_buyer=candidate_value.target_buyer,
        hero_artifact_id="hero",
        carousel_contact_sheet_artifact_id="carousel-sheet",
        product_contact_sheet_artifact_id="product-sheet",
        included_formats=("us_letter_print.v1",),
        verified_claim_ids=("claim-one",),
        page_count=10,
        file_count=3,
        price_minor_units=1200,
        currency="USD",
        overall_qa_score_basis_points=9200,
        warning_codes=(),
        revision_count=0,
        release_candidate_artifact_id="release",
        required_report_artifact_ids=(
            "product-qa",
            "visual-qa",
            "copy-qa",
            "asset-license",
            "claim-evidence",
        ),
        production_ready=True,
    )


@pytest.mark.parametrize(
    ("decision", "state"),
    [
        (ReviewDecision.APPROVE, JobState.APPROVED),
        (ReviewDecision.REJECT, JobState.REJECTED),
    ],
)
def test_final_review_decisions_are_immutable_and_hash_locked(
    tmp_path: Path, decision: ReviewDecision, state: JobState
) -> None:
    product = candidate("review-product")
    artifact_root = tmp_path / "run"
    job = _ready_job(artifact_root)
    result = record_review_decision(
        job,
        _package(product, job),
        decision=decision,
        reason="operator reviewed compact package",
        output_root=tmp_path,
        timestamp="2026-08-03T12:00:00Z",
        artifact_root=artifact_root,
    )

    assert result.job.state is state
    assert result.record_path.is_file()
    assert result.new_revision_job is None
    with pytest.raises(ValueError, match="final review"):
        record_review_decision(
            result.job,
            _package(product, job),
            decision=ReviewDecision.APPROVE,
            reason="cannot reverse",
            output_root=tmp_path,
            timestamp="2026-08-03T12:01:00Z",
        )


def test_request_revision_creates_new_immutable_product_revision(tmp_path: Path) -> None:
    product = candidate("review-product")
    job = _ready_job(tmp_path / "run")
    result = record_review_decision(
        job,
        _package(product, job),
        decision=ReviewDecision.REQUEST_REVISION,
        reason="increase thumbnail contrast",
        output_root=tmp_path,
        timestamp="2026-08-03T12:00:00Z",
    )

    assert result.job.state is JobState.REVISION_REQUESTED
    assert result.new_revision_job is not None
    assert result.new_revision_job.revision == 2
    assert result.new_revision_job.state is JobState.QUEUED
    assert result.new_revision_job.parent_job_id == job.job_id
    assert result.new_revision_job.job_id != job.job_id


def test_fixture_or_incomplete_package_cannot_be_approved(tmp_path: Path) -> None:
    product = candidate("review-product")
    job = _ready_job(tmp_path / "run")
    package = _package(product, job)
    incomplete = dataclasses.replace(
        package,
        package_kind="fixture_escalation",
        production_ready=False,
        warning_codes=("missing_phase4_verified_product",),
    )

    with pytest.raises(ValueError, match="production-ready"):
        record_review_decision(
            job,
            incomplete,
            decision=ReviewDecision.APPROVE,
            reason="not allowed",
            output_root=tmp_path,
            timestamp="2026-08-03T12:00:00Z",
        )


def test_genuine_fixture_escalation_can_be_rejected_or_revised(tmp_path: Path) -> None:
    product = candidate("review-product")
    job = dataclasses.replace(_ready_job(tmp_path / "run"), state=JobState.NEEDS_OPERATOR_REVIEW)
    package = dataclasses.replace(
        _package(product, job),
        package_kind="fixture_escalation",
        production_ready=False,
        warning_codes=("missing_phase4_verified_product",),
        release_candidate_artifact_id=None,
    )

    result = record_review_decision(
        job,
        package,
        decision=ReviewDecision.REQUEST_REVISION,
        reason="supply a Phase 4 verified customer product",
        output_root=tmp_path,
        timestamp="2026-08-03T12:00:00Z",
    )

    assert result.job.state is JobState.REVISION_REQUESTED
    assert result.new_revision_job is not None


def test_approval_rejects_mismatched_product_coordinates(tmp_path: Path) -> None:
    product = candidate("review-product")
    artifact_root = tmp_path / "run"
    job = _ready_job(artifact_root)
    forged = dataclasses.replace(_package(product, job), product_id="other-product")

    with pytest.raises(ValueError, match="coordinates"):
        record_review_decision(
            job,
            forged,
            decision=ReviewDecision.APPROVE,
            reason="must not approve",
            output_root=tmp_path,
            timestamp="2026-08-03T12:00:00Z",
            artifact_root=artifact_root,
        )


def test_approval_rejects_semantically_swapped_artifact_fields(tmp_path: Path) -> None:
    product = candidate("review-product")
    artifact_root = tmp_path / "run"
    job = _ready_job(artifact_root)
    swapped = dataclasses.replace(
        _package(product, job),
        hero_artifact_id="carousel-sheet",
        carousel_contact_sheet_artifact_id="hero",
    )

    with pytest.raises(ValueError, match="semantic artifact"):
        record_review_decision(
            job,
            swapped,
            decision=ReviewDecision.APPROVE,
            reason="must not approve",
            output_root=tmp_path,
            timestamp="2026-08-03T12:00:00Z",
            artifact_root=artifact_root,
        )


@pytest.mark.parametrize("mode", ("missing", "tampered", "invalidated"))
def test_approval_requires_exact_active_artifact_evidence(tmp_path: Path, mode: str) -> None:
    product = candidate("review-product")
    artifact_root = tmp_path / "run"
    job = _ready_job(artifact_root)
    package = _package(product, job)
    if mode == "missing":
        (artifact_root / "artifacts" / "hero.json").unlink()
    elif mode == "tampered":
        (artifact_root / "artifacts" / "hero.json").write_text("changed\n", encoding="utf-8")
    else:
        job = dataclasses.replace(job, invalidated_artifact_ids=("hero",))
        package = dataclasses.replace(package, job_history_sha256=job.history_sha256)

    with pytest.raises(ValueError, match="artifact"):
        record_review_decision(
            job,
            package,
            decision=ReviewDecision.APPROVE,
            reason="must not approve",
            output_root=tmp_path,
            timestamp="2026-08-03T12:00:00Z",
            artifact_root=artifact_root,
        )
