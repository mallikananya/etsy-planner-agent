from __future__ import annotations

import dataclasses

import pytest

from planner_generator.opportunities.models import OpportunityCandidate, OpportunityQueue
from planner_generator.opportunities.scoring import OpportunityScoringPolicy, score_candidate
from planner_generator.opportunities.selection import select_opportunities


def _candidate(candidate_id: str, *, score: int = 8500, **changes) -> OpportunityCandidate:
    dimensions = {
        "buyer_specificity": score,
        "market_relevance": score,
        "product_usefulness": score,
        "template_readiness": score,
        "format_support": score,
        "asset_readiness": score,
        "reference_support": score,
        "collection_fit": score,
        "differentiation": score,
        "commercial_potential": score,
        "generation_risk": 2000,
    }
    values = {
        "candidate_id": candidate_id,
        "product_id": candidate_id,
        "collection_id": "academic-editorial",
        "niche": "student_planning",
        "target_buyer": "university students",
        "product_family": "dated_navigable_planner",
        "functional_job": "coordinate classes and deadlines",
        "emotional_promise": "feel capable and focused",
        "market_evidence": ("signal-student-planning",),
        "reference_pattern_ids": ("structured_medium_density",),
        "production_template_ids": ("weekly_academic_schedule.v1",),
        "supported_format_ids": ("us_letter_print.v1", "tablet_4_3.v1"),
        "asset_ids": ("font-inter",),
        "expected_complexity": 3,
        "commercial_confidence_basis_points": score,
        "similarity_to_existing_basis_points": 1200,
        "estimated_generation_cost_micros": 125000,
        "dimension_scores": dimensions,
        "verified_manifest_path": "tests/fixtures/marketing_studio/verified-product-manifest.json",
        "asset_ready": True,
        "references_consistent": True,
        "functionality_supported": True,
        "legal_uncertainty": False,
    }
    values.update(changes)
    return OpportunityCandidate(**values)


def _policy(**changes) -> OpportunityScoringPolicy:
    values = {
        "minimum_opportunity_score_basis_points": 7800,
        "minimum_commercial_confidence_basis_points": 7600,
        "maximum_existing_similarity_basis_points": 7000,
        "maximum_new_jobs": 2,
        "dimension_weights": {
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
    }
    values.update(changes)
    return OpportunityScoringPolicy(**values)


def test_candidate_scoring_is_explainable_and_deterministic() -> None:
    first = score_candidate(_candidate("candidate-one"), _policy())
    second = score_candidate(_candidate("candidate-one"), _policy())

    assert first == second
    assert first.eligible is True
    assert first.score_basis_points == 8475
    assert sum(item.weight_basis_points for item in first.components) == 10000
    assert {item.dimension for item in first.components} == set(_policy().dimension_weights)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"production_template_ids": ()}, "production-ready template"),
        ({"asset_ready": False}, "required assets"),
        ({"references_consistent": False}, "references conflict"),
        ({"functionality_supported": False}, "unsupported functionality"),
        ({"legal_uncertainty": True}, "legal uncertainty"),
        ({"similarity_to_existing_basis_points": 8000}, "too similar"),
        ({"commercial_confidence_basis_points": 7000}, "commercial confidence"),
    ],
)
def test_unsupported_opportunities_are_rejected_before_generation(change, reason: str) -> None:
    report = score_candidate(_candidate("rejected", **change), _policy())

    assert report.eligible is False
    assert any(reason in item.lower() for item in report.rejection_reasons)


def test_selection_ranks_highest_eligible_candidates_and_respects_daily_limit() -> None:
    selected = select_opportunities(
        (
            _candidate("middle", score=8500),
            _candidate("highest", score=9300),
            _candidate("lowest", score=8000),
            _candidate("blocked", score=9900, asset_ready=False),
        ),
        _policy(maximum_new_jobs=2),
    )

    assert [item.candidate.candidate_id for item in selected.selected] == ["highest", "middle"]
    assert {item.candidate.candidate_id for item in selected.rejected} == {"blocked", "lowest"}
    assert selected.rejected[-1].selection_status in {"INELIGIBLE", "DAILY_LIMIT"}


def test_candidate_models_are_immutable_and_closed() -> None:
    candidate = _candidate("immutable")
    with pytest.raises(dataclasses.FrozenInstanceError):
        candidate.niche = "changed"  # type: ignore[misc]
    with pytest.raises(TypeError):
        candidate.dimension_scores["buyer_specificity"] = 0  # type: ignore[index]
    with pytest.raises(ValueError, match="Unexpected opportunity candidate"):
        OpportunityCandidate.from_dict({**candidate.to_dict(), "seo_name": "mutation"})


def test_opportunity_queue_and_free_text_have_runtime_size_limits() -> None:
    with pytest.raises(ValueError, match="500"):
        dataclasses.replace(_candidate("long-text"), target_buyer="x" * 501)
    repeated = tuple(_candidate("candidate-{:04d}".format(index)) for index in range(1001))
    with pytest.raises(ValueError, match="1000"):
        OpportunityQueue(repeated)
