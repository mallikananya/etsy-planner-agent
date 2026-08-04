"""Aggregate operational visibility without private or free-form content."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Any, Dict, Iterable, Mapping, Tuple

from planner_generator.orchestration.models import FailureCode, JobState, ProductJob


@dataclass(frozen=True)
class OperationalMetrics:
    jobs_evaluated: int
    jobs_selected: int
    jobs_in_progress: int
    jobs_completed: int
    jobs_automatically_revised: int
    jobs_escalated: int
    jobs_blocked: int
    jobs_quarantined: int
    opportunities_rejected: int
    average_attempts_millis: int
    average_processing_time_millis: int
    estimated_generation_cost_micros: int
    template_selection_frequency: Mapping[str, int]
    failure_rate_by_template_basis_points: Mapping[str, int]
    qa_scores_by_product_family_basis_points: Mapping[str, int]
    asset_reuse: Mapping[str, int]
    state_counts: Mapping[str, int]
    schema_version: str = "1.0"

    def __post_init__(self) -> None:
        object.__setattr__(self, "template_selection_frequency", MappingProxyType(dict(sorted(self.template_selection_frequency.items()))))
        object.__setattr__(self, "failure_rate_by_template_basis_points", MappingProxyType(dict(sorted(self.failure_rate_by_template_basis_points.items()))))
        object.__setattr__(self, "qa_scores_by_product_family_basis_points", MappingProxyType(dict(sorted(self.qa_scores_by_product_family_basis_points.items()))))
        object.__setattr__(self, "asset_reuse", MappingProxyType(dict(sorted(self.asset_reuse.items()))))
        object.__setattr__(self, "state_counts", MappingProxyType(dict(sorted(self.state_counts.items()))))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "jobs_evaluated": self.jobs_evaluated,
            "jobs_selected": self.jobs_selected,
            "jobs_in_progress": self.jobs_in_progress,
            "jobs_completed": self.jobs_completed,
            "jobs_automatically_revised": self.jobs_automatically_revised,
            "jobs_escalated": self.jobs_escalated,
            "jobs_blocked": self.jobs_blocked,
            "jobs_quarantined": self.jobs_quarantined,
            "opportunities_rejected": self.opportunities_rejected,
            "average_attempts_millis": self.average_attempts_millis,
            "average_processing_time_millis": self.average_processing_time_millis,
            "estimated_generation_cost_micros": self.estimated_generation_cost_micros,
            "template_selection_frequency": dict(self.template_selection_frequency),
            "failure_rate_by_template_basis_points": dict(self.failure_rate_by_template_basis_points),
            "qa_scores_by_product_family_basis_points": dict(self.qa_scores_by_product_family_basis_points),
            "asset_reuse": dict(self.asset_reuse),
            "state_counts": dict(self.state_counts),
        }


def build_operational_metrics(
    jobs: Iterable[ProductJob],
    *,
    evaluated_count: int,
    selected_count: int,
    template_ids: Tuple[str, ...] = (),
    asset_ids: Tuple[str, ...] = (),
    estimated_generation_cost_micros: int = 0,
    opportunity_rejected_count: int = 0,
    template_ids_by_product: Mapping[str, Tuple[str, ...]] | None = None,
    product_family_by_product: Mapping[str, str] | None = None,
    qa_score_by_product: Mapping[str, int] | None = None,
) -> OperationalMetrics:
    job_values = tuple(jobs)
    states = Counter(job.state.value for job in job_values)
    completed_states = {JobState.READY_FOR_FINAL_REVIEW, JobState.APPROVED}
    in_progress_states = {
        JobState.QUEUED,
        JobState.SPECIFYING,
        JobState.SPECIFIED,
        JobState.DESIGNING,
        JobState.DESIGN_SELECTED,
        JobState.COMPILING,
        JobState.PRODUCT_QA,
        JobState.PRODUCT_VERIFIED,
        JobState.CAMPAIGN_GENERATING,
        JobState.CAMPAIGN_QA,
        JobState.RELEASE_VERIFIED,
        JobState.AUTO_REVISING,
        JobState.RETRY_WAITING,
    }
    total_attempts = sum(job.attempt for job in job_values)
    average_attempts_millis = total_attempts * 1000 // len(job_values) if job_values else 0
    durations = tuple(_duration_millis(job) for job in job_values)
    template_failure_rates = _template_failure_rates(job_values, template_ids_by_product or {})
    family_qa_scores = _family_qa_scores(
        job_values,
        product_family_by_product or {},
        qa_score_by_product or {},
    )
    return OperationalMetrics(
        jobs_evaluated=evaluated_count,
        jobs_selected=selected_count,
        jobs_in_progress=sum(1 for job in job_values if job.state in in_progress_states),
        jobs_completed=sum(1 for job in job_values if job.state in completed_states),
        jobs_automatically_revised=sum(1 for job in job_values if job.total_revision_attempts > 0),
        jobs_escalated=sum(1 for job in job_values if job.state is JobState.NEEDS_OPERATOR_REVIEW),
        jobs_blocked=sum(1 for job in job_values if job.state is JobState.BLOCKED),
        jobs_quarantined=sum(1 for job in job_values if job.state is JobState.QUARANTINED),
        opportunities_rejected=opportunity_rejected_count,
        average_attempts_millis=average_attempts_millis,
        average_processing_time_millis=sum(durations) // len(durations) if durations else 0,
        estimated_generation_cost_micros=estimated_generation_cost_micros,
        template_selection_frequency=Counter(template_ids),
        failure_rate_by_template_basis_points=template_failure_rates,
        qa_scores_by_product_family_basis_points=family_qa_scores,
        asset_reuse=Counter(asset_ids),
        state_counts=states,
    )


def _duration_millis(job: ProductJob) -> int:
    if len(job.transitions) < 2:
        return 0
    start = datetime.fromisoformat(job.transitions[0].timestamp[:-1] + "+00:00")
    end = datetime.fromisoformat(job.transitions[-1].timestamp[:-1] + "+00:00")
    return max(0, int((end - start).total_seconds() * 1000))


def _template_failure_rates(
    jobs: Tuple[ProductJob, ...],
    template_ids_by_product: Mapping[str, Tuple[str, ...]],
) -> Mapping[str, int]:
    totals: Counter[str] = Counter()
    failures: Counter[str] = Counter()
    template_failure_codes = {
        FailureCode.INVALID_DATE,
        FailureCode.BROKEN_HYPERLINK,
        FailureCode.PRINT_MARGIN_FAILURE,
        FailureCode.WEAK_HERO,
        FailureCode.MOCKUP_MISMATCH,
        FailureCode.TEXT_OVERFLOW,
        FailureCode.LOW_CONTRAST,
        FailureCode.MISSING_GENERATED_VARIANT,
        FailureCode.DUPLICATE_CAMPAIGN_COMPOSITION,
        FailureCode.LOW_VISUAL_CONFIDENCE,
    }
    for job in jobs:
        failure_code = job.transitions[-1].failure_code if job.transitions else None
        for template_id in template_ids_by_product.get(job.product_id, ()):
            totals[template_id] += 1
            if failure_code in template_failure_codes:
                failures[template_id] += 1
    return {
        template_id: failures[template_id] * 10000 // total
        for template_id, total in sorted(totals.items())
    }


def _family_qa_scores(
    jobs: Tuple[ProductJob, ...],
    product_family_by_product: Mapping[str, str],
    qa_score_by_product: Mapping[str, int],
) -> Mapping[str, int]:
    values: Dict[str, list[int]] = {}
    for job in jobs:
        family = product_family_by_product.get(job.product_id)
        score = qa_score_by_product.get(job.product_id)
        if family is not None and score is not None:
            values.setdefault(family, []).append(score)
    return {
        family: sum(scores) // len(scores)
        for family, scores in sorted(values.items())
    }
