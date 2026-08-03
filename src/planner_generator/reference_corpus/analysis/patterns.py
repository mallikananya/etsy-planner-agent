"""Cross-reference pattern synthesis with explicit source support."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Dict, Sequence, Tuple

from ..models import ReferenceRecord


@dataclass(frozen=True)
class DerivedPattern:
    pattern_id: str
    principle: str
    source_ids: Tuple[str, ...]
    niches: Tuple[str, ...]
    scope: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "source_ids", tuple(self.source_ids))
        object.__setattr__(self, "niches", tuple(self.niches))


@dataclass(frozen=True)
class PatternSynthesis:
    shared: Tuple[DerivedPattern, ...]
    niche_specific: Tuple[DerivedPattern, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "shared", tuple(self.shared))
        object.__setattr__(self, "niche_specific", tuple(self.niche_specific))

    @property
    def all_patterns(self) -> Tuple[DerivedPattern, ...]:
        return self.shared + self.niche_specific


def synthesize_patterns(records: Sequence[ReferenceRecord]) -> PatternSynthesis:
    """Synthesize shared and source-kind-specific principles deterministically."""

    ordered = tuple(sorted(records, key=lambda item: item.source_id))
    support: Dict[str, list[ReferenceRecord]] = {}
    for record in ordered:
        if record.requires_review:
            continue
        for principle in record.reusable_principles:
            support.setdefault(principle, []).append(record)

    shared = []
    niche_specific = []
    for principle, supporting in sorted(support.items()):
        source_ids = tuple(item.source_id for item in supporting)
        niches = tuple(
            sorted(
                {
                    niche
                    for item in supporting
                    for niche in (item.topics or (item.source_kind.value,))
                }
            )
        )
        scope = "shared" if len(source_ids) >= 2 else "niche_specific"
        pattern = DerivedPattern(
            pattern_id=_pattern_id(scope, principle, source_ids),
            principle=principle,
            source_ids=source_ids,
            niches=niches,
            scope=scope,
        )
        if scope == "shared":
            shared.append(pattern)
        else:
            niche_specific.append(pattern)
    return PatternSynthesis(tuple(shared), tuple(niche_specific))


def _pattern_id(scope: str, principle: str, source_ids: Tuple[str, ...]) -> str:
    payload = "\n".join((scope, principle, *source_ids)).encode("utf-8")
    return "pattern-{}".format(hashlib.sha256(payload).hexdigest()[:12])
