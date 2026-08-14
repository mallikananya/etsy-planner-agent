"""Four-by-three tablet adapter guardrails."""

from __future__ import annotations

from .base import FormatAdapter


def validate_tablet_4_3(adapter: FormatAdapter) -> None:
    if adapter.medium != "tablet":
        raise ValueError("Tablet 4:3 adapters must use the tablet medium.")
    if adapter.dimensions.unit != "px":
        raise ValueError("Tablet adapters must use pixel dimensions.")
    ratio = adapter.dimensions.height / adapter.dimensions.width
    if abs(ratio - (4 / 3)) > 0.001:
        raise ValueError("Tablet 4:3 adapters must preserve a 4:3 portrait ratio.")
    if not adapter.navigation_visible:
        raise ValueError("Tablet adapters must keep navigation visible.")
