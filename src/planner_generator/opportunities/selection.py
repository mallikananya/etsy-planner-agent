"""Deterministic daily opportunity selection."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, Tuple

from .models import OpportunityCandidate
from .scoring import OpportunityScoreReport, OpportunityScoringPolicy, score_candidate


@dataclass(frozen=True)
class OpportunitySelectionItem:
    candidate: OpportunityCandidate
    score_report: OpportunityScoreReport
    selection_status: str
    selection_reason: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "candidate": self.candidate.to_dict(),
            "score_report": self.score_report.to_dict(),
            "selection_status": self.selection_status,
            "selection_reason": self.selection_reason,
        }


@dataclass(frozen=True)
class OpportunitySelection:
    selected: Tuple[OpportunitySelectionItem, ...]
    rejected: Tuple[OpportunitySelectionItem, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "selected": [item.to_dict() for item in self.selected],
            "rejected": [item.to_dict() for item in self.rejected],
        }


def select_opportunities(
    candidates: Iterable[OpportunityCandidate],
    policy: OpportunityScoringPolicy,
) -> OpportunitySelection:
    evaluated = tuple((candidate, score_candidate(candidate, policy)) for candidate in candidates)
    eligible = tuple(
        sorted(
            (item for item in evaluated if item[1].eligible),
            key=lambda item: (-item[1].score_basis_points, item[0].candidate_id),
        )
    )
    chosen = eligible[: policy.maximum_new_jobs]
    limited = eligible[policy.maximum_new_jobs :]
    ineligible = tuple(item for item in evaluated if not item[1].eligible)
    selected = tuple(
        OpportunitySelectionItem(
            candidate=candidate,
            score_report=report,
            selection_status="SELECTED",
            selection_reason="Selected by score rank {} with {} basis points.".format(index, report.score_basis_points),
        )
        for index, (candidate, report) in enumerate(chosen, start=1)
    )
    rejected = tuple(
        OpportunitySelectionItem(
            candidate=candidate,
            score_report=report,
            selection_status="INELIGIBLE",
            selection_reason=" ".join(report.rejection_reasons),
        )
        for candidate, report in sorted(ineligible, key=lambda item: item[0].candidate_id)
    ) + tuple(
        OpportunitySelectionItem(
            candidate=candidate,
            score_report=report,
            selection_status="DAILY_LIMIT",
            selection_reason="Eligible but outside the configured daily production limit.",
        )
        for candidate, report in limited
    )
    return OpportunitySelection(selected=selected, rejected=rejected)
