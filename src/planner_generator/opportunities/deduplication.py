"""Exact opportunity identity checks; no fuzzy discovery or global output lookup."""

from __future__ import annotations

from typing import Iterable, Tuple

from .models import OpportunityCandidate


def duplicate_product_ids(candidates: Iterable[OpportunityCandidate]) -> Tuple[str, ...]:
    seen = set()
    duplicates = set()
    for candidate in candidates:
        if candidate.product_id in seen:
            duplicates.add(candidate.product_id)
        seen.add(candidate.product_id)
    return tuple(sorted(duplicates))
