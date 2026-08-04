"""ISO A4 adapter guardrails."""

from __future__ import annotations

from .base import FormatAdapter


A4_WIDTH_PT = 595.276
A4_HEIGHT_PT = 841.89


def validate_a4(adapter: FormatAdapter) -> None:
    if adapter.medium != "print":
        raise ValueError("A4 adapters must use the print medium.")
    if adapter.dimensions.unit != "pt" or (
        adapter.dimensions.width,
        adapter.dimensions.height,
    ) != (A4_WIDTH_PT, A4_HEIGHT_PT):
        raise ValueError("A4 adapters must use 595.276 by 841.89 points.")
