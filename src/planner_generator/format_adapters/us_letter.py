"""US Letter adapter guardrails."""

from __future__ import annotations

from .base import FormatAdapter


US_LETTER_WIDTH_PT = 612.0
US_LETTER_HEIGHT_PT = 792.0


def validate_us_letter(adapter: FormatAdapter) -> None:
    if adapter.medium != "print":
        raise ValueError("US Letter adapters must use the print medium.")
    if adapter.dimensions.unit != "pt" or (
        adapter.dimensions.width,
        adapter.dimensions.height,
    ) != (US_LETTER_WIDTH_PT, US_LETTER_HEIGHT_PT):
        raise ValueError("US Letter adapters must use 612 by 792 points.")
