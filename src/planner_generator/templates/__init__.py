"""Public contracts for semantic page templates and deterministic ranking."""

from .compatibility import (
    CompatibilityRequest,
    CompatibilityResult,
    evaluate_compatibility,
)
from .models import LayoutRegion, TemplateManifest, TemplateMaturity
from .ranking import (
    RANKING_POLICY_ID,
    RankedTemplate,
    RankingContext,
    ScoreComponent,
    rank_templates,
)
from .registry import TemplateRegistry, load_template_registry


__all__ = (
    "CompatibilityRequest",
    "CompatibilityResult",
    "LayoutRegion",
    "RANKING_POLICY_ID",
    "RankedTemplate",
    "RankingContext",
    "ScoreComponent",
    "TemplateManifest",
    "TemplateMaturity",
    "TemplateRegistry",
    "evaluate_compatibility",
    "load_template_registry",
    "rank_templates",
)
