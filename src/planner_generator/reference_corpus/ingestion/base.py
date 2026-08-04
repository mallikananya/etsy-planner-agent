"""Network-free adapter base contract."""

from __future__ import annotations

from dataclasses import dataclass

from ..analysis.campaign_layer import analyze_campaign_layer
from ..analysis.product_layer import analyze_product_layer
from ..models import CampaignObservation, ProductObservation, SourceKind


@dataclass(frozen=True)
class ReferenceAdapter:
    kind: SourceKind

    def analyze_product(self, text: str) -> ProductObservation:
        return analyze_product_layer(text, self.kind)

    def analyze_campaign(self, text: str) -> CampaignObservation:
        return analyze_campaign_layer(text)
