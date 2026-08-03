"""Deterministic extraction of campaign-only observations."""

from __future__ import annotations

from ..models import CampaignObservation


def analyze_campaign_layer(text: str) -> CampaignObservation:
    """Extract presentation patterns without converting them into product facts."""

    normalized = " ".join(text.lower().split())
    hierarchy = ()
    if "hierarchy" in normalized or "hero" in normalized:
        hierarchy = ("clear primary-to-supporting hierarchy",)
    typography = ()
    if "serif" in normalized and "sans" in normalized:
        typography = ("contrasting serif and sans roles",)
    elif "typography" in normalized:
        typography = ("restrained typography roles",)
    density = ""
    if "low visual density" in normalized or "generous" in normalized:
        density = "low"
    elif "moderate density" in normalized:
        density = "moderate"
    coherence = ()
    if "coherent" in normalized or "restrained" in normalized or "neutral palette" in normalized:
        coherence = ("consistent palette and spacing",)
    hero = ("representative product-led hero",) if "hero" in normalized else ()
    carousel = ("overview-to-detail carousel sequence",) if "carousel" in normalized else ()
    mockup = ("contextual usage mockup",) if "mockup" in normalized else ()
    emotional = ("emotion aligned with the intended use",) if "emotional proof" in normalized or "calm" in normalized else ()
    abundance = ("bounded breadth overview",) if "abundance proof" in normalized or "page overview" in normalized else ()
    return CampaignObservation(
        visual_hierarchy=hierarchy,
        typography=typography,
        density=density,
        coherence=coherence,
        hero_strategy=hero,
        carousel_strategy=carousel,
        mockup_logic=mockup,
        emotional_proof=emotional,
        abundance_proof=abundance,
    )
