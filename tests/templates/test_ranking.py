from __future__ import annotations

from planner_generator.templates.ranking import RankingContext, rank_templates
from planner_generator.templates.registry import TemplateRegistry

from .helpers import ALL_FORMATS, template_manifest


def _context(**changes: object) -> RankingContext:
    values: dict[str, object] = {
        "product_family_id": "dated_navigable_planner",
        "niche_id": "student_planning",
        "page_role": "weekly_schedule",
        "required_format_ids": ALL_FORMATS,
        "design_profile_id": "academic_editorial.v1",
        "available_asset_ids": (),
        "available_reference_patterns": ("structured_medium_density",),
        "historical_qa_scores": {},
        "commercial_presentation_scores": {},
        "failure_risk_scores": {},
        "failed_visual_qa_template_ids": (),
        "autonomous": True,
    }
    values.update(changes)
    return RankingContext(**values)  # type: ignore[arg-type]


def test_ranking_is_deterministic_explainable_and_ties_by_template_id() -> None:
    registry = TemplateRegistry(
        (template_manifest("weekly-b.v1"), template_manifest("weekly-a.v1"))
    )

    first = rank_templates(registry, _context())
    second = rank_templates(registry, _context())

    assert first == second
    assert tuple(item.template_id for item in first) == ("weekly-a.v1", "weekly-b.v1")
    assert first[0].ranking_policy_id == "template-ranking.v1"
    assert first[0].score_components
    assert first[0].explanation
    assert first[0].total_score == round(
        sum(item.points for item in first[0].score_components), 6
    )


def test_ranking_uses_qa_commercial_reference_and_failure_risk_inputs() -> None:
    registry = TemplateRegistry(
        (template_manifest("weekly-safe.v1"), template_manifest("weekly-risky.v1"))
    )
    context = _context(
        historical_qa_scores={"weekly-safe.v1": 0.95, "weekly-risky.v1": 0.9},
        commercial_presentation_scores={
            "weekly-safe.v1": 0.8,
            "weekly-risky.v1": 1.0,
        },
        failure_risk_scores={"weekly-safe.v1": 0.05, "weekly-risky.v1": 0.8},
    )

    ranked = rank_templates(registry, context)

    assert ranked[0].template_id == "weekly-safe.v1"
    components = {item.name: item.points for item in ranked[0].score_components}
    assert components["historical_qa"] > 0
    assert components["commercial_presentation"] > 0
    assert components["failure_risk"] < 0


def test_visual_qa_failure_falls_back_to_next_compatible_template() -> None:
    registry = TemplateRegistry(
        (template_manifest("weekly-best.v1"), template_manifest("weekly-fallback.v1"))
    )
    initial = rank_templates(
        registry,
        _context(historical_qa_scores={"weekly-best.v1": 1.0, "weekly-fallback.v1": 0.8}),
    )
    retried = rank_templates(
        registry,
        _context(
            historical_qa_scores={"weekly-best.v1": 1.0, "weekly-fallback.v1": 0.8},
            failed_visual_qa_template_ids=("weekly-best.v1",),
        ),
    )

    assert initial[0].template_id == "weekly-best.v1"
    assert retried[0].template_id == "weekly-fallback.v1"
    assert all(item.template_id != "weekly-best.v1" for item in retried)


def test_different_niches_select_meaningfully_different_compositions() -> None:
    planner = template_manifest("weekly-academic.v1")
    workbook = template_manifest(
        "brand-foundation-canvas.v1",
        page_role="brand_foundation",
        family="guided_workbook",
        niche="small_business_branding",
        design_profile="modern_business.v1",
    )
    registry = TemplateRegistry((planner, workbook))

    planner_ranked = rank_templates(registry, _context())
    workbook_ranked = rank_templates(
        registry,
        _context(
            product_family_id="guided_workbook",
            niche_id="small_business_branding",
            page_role="brand_foundation",
            design_profile_id="modern_business.v1",
        ),
    )

    assert planner_ranked[0].manifest.composition_variant == "academic_schedule"
    assert workbook_ranked[0].manifest.composition_variant != "academic_schedule"


def test_ranking_rejects_stale_or_mistyped_template_ids() -> None:
    registry = TemplateRegistry((template_manifest("weekly-known.v1"),))

    for context in (
        _context(historical_qa_scores={"weekly-typo.v1": 1.0}),
        _context(failed_visual_qa_template_ids=("weekly-typo.v1",)),
    ):
        try:
            rank_templates(registry, context)
        except ValueError as error:
            assert "unknown template_id" in str(error)
        else:
            raise AssertionError("stale ranking input was silently ignored")
