"""Deterministic product, campaign, and cross-reference analysis."""

from .campaign_layer import analyze_campaign_layer
from .patterns import DerivedPattern, PatternSynthesis, synthesize_patterns
from .product_layer import analyze_product_layer

__all__ = [
    "DerivedPattern",
    "PatternSynthesis",
    "analyze_campaign_layer",
    "analyze_product_layer",
    "synthesize_patterns",
]
