from __future__ import annotations

import json
from pathlib import Path
from threading import Lock
from time import sleep

from planner_generator.campaign.io import sha256_bytes
from planner_generator.opportunities.models import OpportunityCandidate
from planner_generator.opportunities.scoring import OpportunityScoringPolicy
from planner_generator.orchestration.dependency_graph import PipelineStage
from planner_generator.orchestration.models import ArtifactBinding, FailureCode
from planner_generator.orchestration.scheduler import StageExecution, StageFailure, StageRequest


def candidate(candidate_id: str, *, manifest: str = "verified.json") -> OpportunityCandidate:
    scores = {
        "buyer_specificity": 9000,
        "market_relevance": 9000,
        "product_usefulness": 9000,
        "template_readiness": 9000,
        "format_support": 9000,
        "asset_readiness": 9000,
        "reference_support": 9000,
        "collection_fit": 9000,
        "differentiation": 9000,
        "commercial_potential": 9000,
        "generation_risk": 1000,
    }
    return OpportunityCandidate(
        candidate_id=candidate_id,
        product_id=candidate_id,
        collection_id="academic-editorial",
        niche="student_planning",
        target_buyer="students",
        product_family="dated_navigable_planner",
        functional_job="coordinate deadlines",
        emotional_promise="feel focused",
        market_evidence=("signal",),
        reference_pattern_ids=("pattern",),
        production_template_ids=("template.v1",),
        supported_format_ids=("us_letter_print.v1",),
        asset_ids=("asset",),
        expected_complexity=2,
        commercial_confidence_basis_points=9000,
        similarity_to_existing_basis_points=1000,
        estimated_generation_cost_micros=1000,
        dimension_scores=scores,
        verified_manifest_path=manifest,
        asset_ready=True,
        references_consistent=True,
        functionality_supported=True,
        legal_uncertainty=False,
    )


def scoring_policy(maximum_new_jobs: int = 8) -> OpportunityScoringPolicy:
    return OpportunityScoringPolicy(
        minimum_opportunity_score_basis_points=7800,
        minimum_commercial_confidence_basis_points=7600,
        maximum_existing_similarity_basis_points=7000,
        maximum_new_jobs=maximum_new_jobs,
        dimension_weights={
            "buyer_specificity": 900,
            "market_relevance": 1100,
            "product_usefulness": 1100,
            "template_readiness": 1200,
            "format_support": 800,
            "asset_readiness": 900,
            "reference_support": 800,
            "collection_fit": 600,
            "differentiation": 1100,
            "commercial_potential": 1000,
            "generation_risk": 500,
        },
    )


class SuccessfulRunner:
    subsystem_version = "successful-runner.v1"

    def __init__(self, *, delay: float = 0.0) -> None:
        self.delay = delay
        self.active = 0
        self.maximum_active = 0
        self.roots: set[Path] = set()
        self._lock = Lock()

    def execute_stage(self, request: StageRequest) -> StageExecution:
        with self._lock:
            self.active += 1
            self.maximum_active = max(self.maximum_active, self.active)
            self.roots.add(request.job_root)
        try:
            if self.delay:
                sleep(self.delay)
            request.stage_output_root.mkdir(parents=True, exist_ok=True)
            artifact_ids = {
                PipelineStage.PRODUCT_QA: ("product-qa", "product-sheet"),
                PipelineStage.CAMPAIGN: ("hero", "carousel-sheet"),
                PipelineStage.CAMPAIGN_QA: ("visual-qa", "copy-qa", "asset-license", "claim-evidence"),
                PipelineStage.RELEASE: ("release",),
            }.get(request.stage, ("{}-receipt".format(request.stage.value),))
            artifacts = []
            for artifact_id in artifact_ids:
                payload = {
                    "artifact_id": artifact_id,
                    "candidate_id": request.candidate.candidate_id,
                    "stage": request.stage.value,
                    "attempt": request.attempt,
                    "stage_attempt": request.stage_attempt,
                }
                content = (json.dumps(payload, sort_keys=True) + "\n").encode("utf-8")
                path = request.stage_output_root / "{}.json".format(artifact_id)
                path.write_bytes(content)
                artifacts.append(
                    ArtifactBinding(
                        artifact_id=artifact_id,
                        stage=request.stage,
                        relative_path=path.relative_to(request.job_root).as_posix(),
                        sha256=sha256_bytes(content),
                    )
                )
            return StageExecution(
                stage=request.stage,
                artifacts=tuple(artifacts),
                qa_decision="PASS",
                qa_score_basis_points=9200,
                production_ready=request.stage is PipelineStage.RELEASE,
                metadata={
                    "mode": "test-production",
                    "product_name": request.candidate.product_id.replace("-", " ").title(),
                    "formats": request.candidate.supported_format_ids,
                    "claim_ids": ("verified-stage-receipt",),
                    "page_count": 10,
                    "price_minor_units": 1200,
                    "currency": "USD",
                },
            )
        finally:
            with self._lock:
                self.active -= 1


class FailOnceRunner(SuccessfulRunner):
    def __init__(self, failure_code: FailureCode, failed_stage: PipelineStage) -> None:
        super().__init__()
        self.failure_code = failure_code
        self.failed_stage = failed_stage
        self.failed = False

    def execute_stage(self, request: StageRequest) -> StageExecution:
        if request.stage is self.failed_stage and not self.failed:
            self.failed = True
            raise StageFailure(self.failure_code, "planned test failure")
        return super().execute_stage(request)
