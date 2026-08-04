"""Integer-only explainable opportunity scoring and eligibility gates."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Dict, Mapping, Tuple

from planner_generator.product_specification.validation import require_object_fields

from .models import OpportunityCandidate, SCORE_DIMENSIONS


@dataclass(frozen=True)
class OpportunityScoringPolicy:
    minimum_opportunity_score_basis_points: int
    minimum_commercial_confidence_basis_points: int
    maximum_existing_similarity_basis_points: int
    maximum_new_jobs: int
    dimension_weights: Mapping[str, int]

    def __post_init__(self) -> None:
        for field_name in (
            "minimum_opportunity_score_basis_points",
            "minimum_commercial_confidence_basis_points",
            "maximum_existing_similarity_basis_points",
        ):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 10000:
                raise ValueError("{} must be an integer from 0 through 10000.".format(field_name))
        if isinstance(self.maximum_new_jobs, bool) or not isinstance(self.maximum_new_jobs, int) or not 1 <= self.maximum_new_jobs <= 100:
            raise ValueError("maximum_new_jobs must be an integer from 1 through 100.")
        if not isinstance(self.dimension_weights, Mapping) or set(self.dimension_weights) != set(SCORE_DIMENSIONS):
            raise ValueError("dimension_weights must contain the exact Phase 6 scoring dimensions.")
        weights = dict(self.dimension_weights)
        if any(isinstance(value, bool) or not isinstance(value, int) or value < 0 for value in weights.values()):
            raise ValueError("dimension_weights must be non-negative integers.")
        if sum(weights.values()) != 10000:
            raise ValueError("dimension_weights must sum to 10000 basis points.")
        object.__setattr__(self, "dimension_weights", MappingProxyType(weights))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "OpportunityScoringPolicy":
        require_object_fields(
            data,
            (
                "minimum_opportunity_score_basis_points",
                "minimum_commercial_confidence_basis_points",
                "maximum_existing_similarity_basis_points",
                "maximum_new_jobs",
                "dimension_weights",
            ),
            label="opportunity scoring policy",
        )
        return cls(**data)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "minimum_opportunity_score_basis_points": self.minimum_opportunity_score_basis_points,
            "minimum_commercial_confidence_basis_points": self.minimum_commercial_confidence_basis_points,
            "maximum_existing_similarity_basis_points": self.maximum_existing_similarity_basis_points,
            "maximum_new_jobs": self.maximum_new_jobs,
            "dimension_weights": dict(self.dimension_weights),
        }


@dataclass(frozen=True)
class ScoreComponent:
    dimension: str
    input_basis_points: int
    weight_basis_points: int
    contribution_basis_points: int
    is_risk: bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "dimension": self.dimension,
            "input_basis_points": self.input_basis_points,
            "weight_basis_points": self.weight_basis_points,
            "contribution_basis_points": self.contribution_basis_points,
            "is_risk": self.is_risk,
        }


@dataclass(frozen=True)
class OpportunityScoreReport:
    candidate_id: str
    score_basis_points: int
    eligible: bool
    rejection_reasons: Tuple[str, ...]
    components: Tuple[ScoreComponent, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "score_basis_points": self.score_basis_points,
            "eligible": self.eligible,
            "rejection_reasons": list(self.rejection_reasons),
            "components": [item.to_dict() for item in self.components],
        }


def score_candidate(
    candidate: OpportunityCandidate,
    policy: OpportunityScoringPolicy,
) -> OpportunityScoreReport:
    components = []
    score = 0
    for dimension in SCORE_DIMENSIONS:
        input_score = candidate.dimension_scores[dimension]
        is_risk = dimension == "generation_risk"
        effective_score = 10000 - input_score if is_risk else input_score
        contribution = effective_score * policy.dimension_weights[dimension] // 10000
        score += contribution
        components.append(
            ScoreComponent(
                dimension=dimension,
                input_basis_points=input_score,
                weight_basis_points=policy.dimension_weights[dimension],
                contribution_basis_points=contribution,
                is_risk=is_risk,
            )
        )
    reasons = list(_hard_gate_reasons(candidate, policy))
    if score < policy.minimum_opportunity_score_basis_points:
        reasons.append(
            "Opportunity score {} is below the configured minimum {}.".format(
                score, policy.minimum_opportunity_score_basis_points
            )
        )
    return OpportunityScoreReport(
        candidate_id=candidate.candidate_id,
        score_basis_points=score,
        eligible=not reasons,
        rejection_reasons=tuple(reasons),
        components=tuple(components),
    )


def _hard_gate_reasons(
    candidate: OpportunityCandidate,
    policy: OpportunityScoringPolicy,
) -> Tuple[str, ...]:
    reasons = []
    if not candidate.production_template_ids:
        reasons.append("No production-ready template family supports this opportunity.")
    if not candidate.asset_ready or not candidate.asset_ids:
        reasons.append("Required assets are unavailable or unapproved.")
    if not candidate.references_consistent:
        reasons.append("References conflict materially.")
    if not candidate.functionality_supported:
        reasons.append("Opportunity depends on unsupported functionality.")
    if candidate.legal_uncertainty:
        reasons.append("Legal uncertainty requires operator review before generation.")
    if candidate.similarity_to_existing_basis_points > policy.maximum_existing_similarity_basis_points:
        reasons.append("Opportunity is too similar to an existing product.")
    if candidate.commercial_confidence_basis_points < policy.minimum_commercial_confidence_basis_points:
        reasons.append("Commercial confidence is below the configured threshold.")
    return tuple(reasons)
