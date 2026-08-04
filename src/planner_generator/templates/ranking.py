"""Deterministic, explainable ranking for compatible page-template variants."""

from __future__ import annotations

import math
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping, Tuple

from .compatibility import CompatibilityRequest, evaluate_compatibility
from .models import TemplateManifest, TemplateMaturity, _identifier_tuple
from .registry import TemplateRegistry


RANKING_POLICY_ID = "template-ranking.v1"


@dataclass(frozen=True)
class ScoreComponent:
    name: str
    points: int
    rationale: str


@dataclass(frozen=True)
class RankedTemplate:
    manifest: TemplateManifest
    ranking_policy_id: str
    total_score: int
    score_components: Tuple[ScoreComponent, ...]
    explanation: Tuple[str, ...]

    @property
    def template_id(self) -> str:
        return self.manifest.template_id


@dataclass(frozen=True)
class RankingContext:
    product_family_id: str
    niche_id: str
    page_role: str
    required_format_ids: Tuple[str, ...]
    design_profile_id: str
    available_asset_ids: Tuple[str, ...] = ()
    available_reference_patterns: Tuple[str, ...] = ()
    compatible_template_families: Tuple[str, ...] = ()
    historical_qa_scores: Mapping[str, float] = MappingProxyType({})
    commercial_presentation_scores: Mapping[str, float] = MappingProxyType({})
    failure_risk_scores: Mapping[str, float] = MappingProxyType({})
    failed_visual_qa_template_ids: Tuple[str, ...] = ()
    autonomous: bool = False

    def __post_init__(self) -> None:
        identifiers = (
            "product_family_id",
            "niche_id",
            "page_role",
            "design_profile_id",
        )
        for field_name in identifiers:
            object.__setattr__(
                self,
                field_name,
                _identifier_tuple((getattr(self, field_name),), field_name)[0],
            )
        for field_name, allow_empty in (
            ("required_format_ids", False),
            ("available_asset_ids", True),
            ("available_reference_patterns", True),
            ("compatible_template_families", True),
            ("failed_visual_qa_template_ids", True),
        ):
            object.__setattr__(
                self,
                field_name,
                _identifier_tuple(
                    getattr(self, field_name), field_name, allow_empty=allow_empty
                ),
            )
        for field_name in (
            "historical_qa_scores",
            "commercial_presentation_scores",
            "failure_risk_scores",
        ):
            object.__setattr__(
                self,
                field_name,
                _frozen_scores(getattr(self, field_name), field_name),
            )
        if not isinstance(self.autonomous, bool):
            raise TypeError("autonomous must be a boolean.")

    def compatibility_request(self) -> CompatibilityRequest:
        return CompatibilityRequest(
            product_family_id=self.product_family_id,
            niche_id=self.niche_id,
            page_role=self.page_role,
            required_format_ids=self.required_format_ids,
            design_profile_id=self.design_profile_id,
            available_asset_ids=self.available_asset_ids,
            available_reference_patterns=self.available_reference_patterns,
            compatible_template_families=self.compatible_template_families,
            autonomous=self.autonomous,
        )


def rank_templates(
    registry: TemplateRegistry, context: RankingContext
) -> Tuple[RankedTemplate, ...]:
    """Return compatible candidates ordered by score then stable template ID."""

    if not isinstance(registry, TemplateRegistry):
        raise TypeError("registry must be a TemplateRegistry.")
    if not isinstance(context, RankingContext):
        raise TypeError("context must be a RankingContext.")
    _validate_ranking_template_ids(registry, context)
    failed = set(context.failed_visual_qa_template_ids)
    request = context.compatibility_request()
    ranked = []
    for manifest in registry.templates:
        if manifest.template_id in failed:
            continue
        compatibility = evaluate_compatibility(manifest, request)
        if not compatibility.compatible:
            continue
        components = _score_components(manifest, context)
        total = sum(item.points for item in components)
        ranked.append(
            RankedTemplate(
                manifest=manifest,
                ranking_policy_id=RANKING_POLICY_ID,
                total_score=total,
                score_components=components,
                explanation=tuple(
                    "{}: {:+.3f} — {}".format(
                        item.name, item.points, item.rationale
                    )
                    for item in components
                ),
            )
        )
    return tuple(sorted(ranked, key=lambda item: (-item.total_score, item.template_id)))


def _validate_ranking_template_ids(
    registry: TemplateRegistry, context: RankingContext
) -> None:
    supplied = set(context.failed_visual_qa_template_ids)
    supplied.update(context.historical_qa_scores)
    supplied.update(context.commercial_presentation_scores)
    supplied.update(context.failure_risk_scores)
    unknown = supplied - set(registry.template_ids)
    if unknown:
        raise ValueError(
            "Ranking input contains unknown template_id(s): {}.".format(
                ", ".join(sorted(unknown))
            )
        )


def _score_components(
    manifest: TemplateManifest, context: RankingContext
) -> Tuple[ScoreComponent, ...]:
    required_asset_count = len(manifest.required_asset_ids)
    asset_ratio = (
        1.0
        if not required_asset_count
        else len(
            set(manifest.required_asset_ids).intersection(context.available_asset_ids)
        )
        / required_asset_count
    )
    pattern_count = len(manifest.validated_reference_patterns)
    reference_ratio = (
        1.0
        if not pattern_count
        else len(
            set(manifest.validated_reference_patterns).intersection(
                context.available_reference_patterns
            )
        )
        / pattern_count
    )
    qa_score = context.historical_qa_scores.get(manifest.template_id, 0.5)
    commercial_score = context.commercial_presentation_scores.get(
        manifest.template_id, 0.5
    )
    failure_risk = context.failure_risk_scores.get(manifest.template_id, 0.2)
    maturity_points = {
        TemplateMaturity.PRODUCTION: 400,
        TemplateMaturity.VALIDATED: 200,
        TemplateMaturity.EXPERIMENTAL: 0,
        TemplateMaturity.DEPRECATED: -400,
    }[manifest.maturity]
    return (
        ScoreComponent("structural_family", 2400, "structural family is supported"),
        ScoreComponent("niche_relevance", 1600, "niche is explicitly supported"),
        ScoreComponent("format_coverage", 1200, "all required formats are supported"),
        ScoreComponent("design_profile", 1000, "design profile is compatible"),
        ScoreComponent(
            "asset_availability",
            round(800 * asset_ratio),
            "{:.0%} of required approved assets are available".format(asset_ratio),
        ),
        ScoreComponent(
            "reference_alignment",
            round(800 * reference_ratio),
            "{:.0%} of validated reference patterns are available".format(
                reference_ratio
            ),
        ),
        ScoreComponent(
            "historical_qa",
            round(1000 * qa_score),
            "historical QA score is {:.3f}".format(qa_score),
        ),
        ScoreComponent(
            "commercial_presentation",
            round(800 * commercial_score),
            "commercial presentation score is {:.3f}".format(commercial_score),
        ),
        ScoreComponent(
            "maturity",
            maturity_points,
            "template maturity is {}".format(manifest.maturity.value),
        ),
        ScoreComponent(
            "failure_risk",
            round(-1500 * failure_risk),
            "predicted failure risk is {:.3f}".format(failure_risk),
        ),
    )


def _frozen_scores(values: Mapping[str, float], field_name: str) -> Mapping[str, float]:
    if not isinstance(values, Mapping):
        raise TypeError("{} must be a mapping.".format(field_name))
    if len(values) > 128:
        raise ValueError("{} supports at most 128 entries.".format(field_name))
    normalized = {}
    for template_id, raw_score in values.items():
        _identifier_tuple((template_id,), "{} template_id".format(field_name))
        if isinstance(raw_score, bool) or not isinstance(raw_score, (int, float)):
            raise TypeError("{} values must be JSON numbers.".format(field_name))
        score = float(raw_score)
        if not math.isfinite(score) or score < 0 or score > 1:
            raise ValueError("{} values must be between 0 and 1.".format(field_name))
        normalized[template_id] = score
    return MappingProxyType(dict(sorted(normalized.items())))


__all__ = (
    "RANKING_POLICY_ID",
    "RankedTemplate",
    "RankingContext",
    "ScoreComponent",
    "rank_templates",
)
