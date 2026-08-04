"""Generic public product and visual-reference adapters."""

from __future__ import annotations

from .base import ReferenceAdapter
from ..models import CampaignObservation, ProductObservation, SourceKind


class PublicProductPageAdapter(ReferenceAdapter):
    def __init__(self) -> None:
        super().__init__(SourceKind.PUBLIC_PRODUCT_PAGE)


class VisualReferenceAdapter(ReferenceAdapter):
    def __init__(self) -> None:
        super().__init__(SourceKind.VISUAL_REFERENCE)


class PublicDocumentAdapter(ReferenceAdapter):
    """Evidence-only adapter for policy, standard, and technical documents."""

    def __init__(self) -> None:
        super().__init__(SourceKind.PUBLIC_DOCUMENT)

    def analyze_product(self, text: str) -> ProductObservation:
        del text
        return ProductObservation()

    def analyze_campaign(self, text: str) -> CampaignObservation:
        del text
        return CampaignObservation()
