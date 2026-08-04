"""Deterministic final-review inbox aggregation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, Tuple

from .release_summary import ReleaseReviewPackage


@dataclass(frozen=True)
class ReleaseReviewInbox:
    batch_id: str
    items: Tuple[ReleaseReviewPackage, ...]
    schema_version: str = "1.0"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "batch_id": self.batch_id,
            "items": [item.to_dict() for item in sorted(self.items, key=lambda value: value.product_id)],
        }


def build_release_inbox(batch_id: str, packages: Iterable[ReleaseReviewPackage]) -> ReleaseReviewInbox:
    return ReleaseReviewInbox(batch_id=batch_id, items=tuple(packages))
