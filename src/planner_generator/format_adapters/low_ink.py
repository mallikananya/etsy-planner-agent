"""Low-ink adapter guardrails."""

from __future__ import annotations

from .base import FormatAdapter


def validate_low_ink(adapter: FormatAdapter) -> None:
    if adapter.medium != "low_ink":
        raise ValueError("Low-ink adapters must use the low_ink medium.")
    if not adapter.strip_decorations or adapter.decoration_density != 0:
        raise ValueError("Low-ink adapters must remove all optional decoration.")
    if not adapter.print_safe_colors:
        raise ValueError("Low-ink adapters must use print-safe colors.")
