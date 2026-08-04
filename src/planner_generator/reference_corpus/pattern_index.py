"""Stable Phase 3 principle identifiers bound to exact Phase 2 corpus evidence."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Mapping, Sequence, Tuple

from .registry import ReferenceRegistry


PATTERN_INDEX_SCHEMA_VERSION = "1.0"
MAX_PATTERN_INDEX_BYTES = 512 * 1024
MAX_PATTERNS = 200
_IDENTIFIER = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _closed(data: Mapping[str, Any], fields: Sequence[str], label: str) -> None:
    if not isinstance(data, Mapping):
        raise TypeError("{} must be a mapping.".format(label))
    expected = set(fields)
    if set(data) != expected:
        raise ValueError(
            "{} must contain only: {}.".format(label, ", ".join(sorted(expected)))
        )


def _identifier(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError("{} must be a lowercase path-safe identifier.".format(field_name))
    return value


def _identifiers(values: object, field_name: str) -> Tuple[str, ...]:
    if not isinstance(values, list) or not values:
        raise TypeError("{} must be a non-empty array.".format(field_name))
    items = tuple(_identifier(item, field_name) for item in values)
    if len(items) != len(set(items)):
        raise ValueError("{} cannot contain duplicates.".format(field_name))
    return tuple(sorted(items))


@dataclass(frozen=True)
class ReferencePattern:
    pattern_id: str
    principle: str
    source_ids: Tuple[str, ...]
    niches: Tuple[str, ...]
    confidence: str
    review_status: str

    def __post_init__(self) -> None:
        _identifier(self.pattern_id, "pattern_id")
        if not isinstance(self.principle, str) or not self.principle.strip():
            raise ValueError("Pattern principle must not be empty.")
        if len(self.principle) > 1000:
            raise ValueError("Pattern principle exceeds the character limit.")
        object.__setattr__(
            self, "source_ids", _identifiers(list(self.source_ids), "source_ids")
        )
        object.__setattr__(self, "niches", _identifiers(list(self.niches), "niches"))
        if self.confidence not in {"low", "medium", "high"}:
            raise ValueError("Pattern confidence must be low, medium, or high.")
        if self.review_status not in {"reviewed", "validated"}:
            raise ValueError("Pattern review_status must be reviewed or validated.")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ReferencePattern":
        fields = (
            "pattern_id",
            "principle",
            "source_ids",
            "niches",
            "confidence",
            "review_status",
        )
        _closed(data, fields, "reference pattern")
        return cls(
            pattern_id=data["pattern_id"],
            principle=data["principle"],
            source_ids=tuple(data["source_ids"]),
            niches=tuple(data["niches"]),
            confidence=data["confidence"],
            review_status=data["review_status"],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "pattern_id": self.pattern_id,
            "principle": self.principle,
            "source_ids": list(self.source_ids),
            "niches": list(self.niches),
            "confidence": self.confidence,
            "review_status": self.review_status,
        }


@dataclass(frozen=True)
class ReferencePatternIndex:
    reference_registry_sha256: str
    patterns: Tuple[ReferencePattern, ...]
    schema_version: str = PATTERN_INDEX_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != PATTERN_INDEX_SCHEMA_VERSION:
            raise ValueError("Unsupported reference pattern index schema_version.")
        if not _SHA256.fullmatch(self.reference_registry_sha256):
            raise ValueError("reference_registry_sha256 must be a SHA-256 digest.")
        patterns = tuple(self.patterns)
        if not patterns or len(patterns) > MAX_PATTERNS:
            raise ValueError("Reference pattern index has an invalid pattern count.")
        identifiers = tuple(item.pattern_id for item in patterns)
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Reference pattern IDs must be unique.")
        object.__setattr__(
            self, "patterns", tuple(sorted(patterns, key=lambda item: item.pattern_id))
        )

    @property
    def pattern_ids(self) -> Tuple[str, ...]:
        return tuple(item.pattern_id for item in self.patterns)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ReferencePatternIndex":
        fields = ("schema_version", "reference_registry_sha256", "patterns")
        _closed(data, fields, "reference pattern index")
        if not isinstance(data["patterns"], list):
            raise TypeError("Reference pattern index patterns must be an array.")
        return cls(
            schema_version=data["schema_version"],
            reference_registry_sha256=data["reference_registry_sha256"],
            patterns=tuple(ReferencePattern.from_dict(item) for item in data["patterns"]),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "reference_registry_sha256": self.reference_registry_sha256,
            "patterns": [item.to_dict() for item in self.patterns],
        }


def load_reference_pattern_index(
    path: str | Path, registry: ReferenceRegistry
) -> ReferencePatternIndex:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise ValueError("Reference pattern index must be a non-symlink file.")
    if source.stat().st_size > MAX_PATTERN_INDEX_BYTES:
        raise ValueError("Reference pattern index exceeds the byte limit.")
    try:
        payload = json.loads(
            source.read_text(encoding="utf-8"),
            object_pairs_hook=_reject_duplicates,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Reference pattern index must be valid UTF-8 JSON.") from error
    index = ReferencePatternIndex.from_dict(payload)
    if index.reference_registry_sha256 != registry.sha256:
        raise ValueError("Reference pattern index has a stale registry digest.")
    unknown = {
        source_id
        for pattern in index.patterns
        for source_id in pattern.source_ids
        if source_id not in registry.source_ids
    }
    if unknown:
        raise ValueError(
            "Reference pattern index cites unknown sources: {}.".format(
                ", ".join(sorted(unknown))
            )
        )
    return index


def _reject_duplicates(pairs: Sequence[Tuple[str, Any]]) -> Dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key '{}'.".format(key))
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError("Non-finite JSON number '{}' is not supported.".format(value))


__all__ = (
    "ReferencePattern",
    "ReferencePatternIndex",
    "load_reference_pattern_index",
)
