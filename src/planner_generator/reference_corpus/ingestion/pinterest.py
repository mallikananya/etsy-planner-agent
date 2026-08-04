"""Pinterest reference adapter."""

from __future__ import annotations

from .base import ReferenceAdapter
from ..models import SourceKind


class PinterestAdapter(ReferenceAdapter):
    def __init__(self) -> None:
        super().__init__(SourceKind.PINTEREST)
