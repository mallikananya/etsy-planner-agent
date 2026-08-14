"""Etsy shop reference adapter."""

from __future__ import annotations

from .base import ReferenceAdapter
from ..models import SourceKind


class EtsyShopAdapter(ReferenceAdapter):
    def __init__(self) -> None:
        super().__init__(SourceKind.ETSY_SHOP)
