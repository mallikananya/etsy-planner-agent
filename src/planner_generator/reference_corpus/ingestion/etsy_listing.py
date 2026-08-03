"""Etsy listing reference adapter."""

from __future__ import annotations

from .base import ReferenceAdapter
from ..models import SourceKind


class EtsyListingAdapter(ReferenceAdapter):
    def __init__(self) -> None:
        super().__init__(SourceKind.ETSY_LISTING)
