"""Immutable reference-corpus models."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, ClassVar, Dict, Sequence, Tuple
from urllib.parse import urlparse

from .errors import ReferenceValidationError


SCHEMA_VERSION = "1.0"


def _non_empty(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ReferenceValidationError(f"{field_name} must be a non-empty string")
    return value.strip()


def _string_tuple(values: Sequence[object], field_name: str) -> Tuple[str, ...]:
    normalized = tuple(_non_empty(value, field_name) for value in values)
    if not normalized:
        raise ReferenceValidationError(f"{field_name} must contain at least one value")
    if len(set(normalized)) != len(normalized):
        raise ReferenceValidationError(f"{field_name} cannot contain duplicate values")
    return normalized


@dataclass(frozen=True)
class ReferenceSource:
    """One authoritative public source used to derive a product capability."""

    source_id: str
    title: str
    url: str
    publisher: str
    source_type: str
    accessed_on: str
    topics: Sequence[str]
    usage_notes: str
    license_notes: str

    def __post_init__(self) -> None:
        for field_name in (
            "source_id",
            "title",
            "publisher",
            "source_type",
            "accessed_on",
            "usage_notes",
            "license_notes",
        ):
            object.__setattr__(
                self, field_name, _non_empty(getattr(self, field_name), field_name)
            )
        try:
            date.fromisoformat(self.accessed_on)
        except ValueError as error:
            raise ReferenceValidationError(
                "accessed_on must be a valid ISO 8601 calendar date"
            ) from error
        url = _non_empty(self.url, "url")
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ReferenceValidationError("url must be an absolute http or https URL")
        object.__setattr__(self, "url", url)
        object.__setattr__(self, "topics", _string_tuple(self.topics, "topics"))

    @property
    def id(self) -> str:
        """Convenience alias for systems that use generic resource IDs."""

        return self.source_id

    @property
    def authority(self) -> str:
        """Backward-compatible descriptive alias for the source publisher."""

        return self.publisher

    @property
    def summary(self) -> str:
        """Backward-compatible descriptive alias for the source usage notes."""

        return self.usage_notes

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ReferenceSource":
        if not isinstance(data, dict):
            raise ReferenceValidationError("Each reference source must be a mapping")
        required = (
            "source_id",
            "title",
            "url",
            "publisher",
            "source_type",
            "accessed_on",
            "topics",
            "usage_notes",
            "license_notes",
        )
        missing = tuple(field for field in required if field not in data)
        if missing:
            raise ReferenceValidationError(
                f"Reference source is missing required fields: {', '.join(missing)}"
            )
        unexpected = sorted(set(data).difference(required))
        if unexpected:
            raise ReferenceValidationError(
                f"Reference source contains unknown fields: {', '.join(unexpected)}"
            )
        return cls(
            source_id=data["source_id"],
            title=data["title"],
            url=data["url"],
            publisher=data["publisher"],
            source_type=data["source_type"],
            accessed_on=data["accessed_on"],
            topics=data["topics"],
            usage_notes=data["usage_notes"],
            license_notes=data["license_notes"],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_id": self.source_id,
            "title": self.title,
            "url": self.url,
            "publisher": self.publisher,
            "source_type": self.source_type,
            "accessed_on": self.accessed_on,
            "topics": list(self.topics),
            "usage_notes": self.usage_notes,
            "license_notes": self.license_notes,
        }


@dataclass(frozen=True)
class ReferenceCorpus:
    """A deterministic, versioned collection of unique public sources."""

    schema_version: str
    sources: Sequence[ReferenceSource]

    CURRENT_SCHEMA_VERSION: ClassVar[str] = SCHEMA_VERSION

    def __post_init__(self) -> None:
        version = _non_empty(self.schema_version, "schema_version")
        if version != SCHEMA_VERSION:
            raise ReferenceValidationError(
                f"Unsupported reference schema_version '{version}'; expected '{SCHEMA_VERSION}'"
            )
        sources = tuple(sorted(self.sources, key=lambda source: source.source_id))
        if not sources:
            raise ReferenceValidationError("Reference corpus must contain at least one source")
        _reject_duplicates(sources, "source_id", "source IDs")
        _reject_duplicates(sources, "url", "source URLs")
        object.__setattr__(self, "schema_version", version)
        object.__setattr__(self, "sources", sources)

    @property
    def source_ids(self) -> Tuple[str, ...]:
        return tuple(source.source_id for source in self.sources)

    def source(self, source_id: str) -> ReferenceSource:
        for item in self.sources:
            if item.source_id == source_id:
                return item
        raise KeyError(source_id)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ReferenceCorpus":
        if not isinstance(data, dict):
            raise ReferenceValidationError("Reference corpus root must be a mapping")
        raw_sources = data.get("sources")
        if not isinstance(raw_sources, list):
            raise ReferenceValidationError("sources must be a list")
        unexpected = sorted(set(data).difference({"schema_version", "sources"}))
        if unexpected:
            raise ReferenceValidationError(
                f"Reference corpus contains unknown fields: {', '.join(unexpected)}"
            )
        return cls(
            schema_version=data.get("schema_version", ""),
            sources=tuple(ReferenceSource.from_dict(item) for item in raw_sources),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "sources": [source.to_dict() for source in self.sources],
        }


def _reject_duplicates(
    sources: Sequence[ReferenceSource], attribute: str, label: str
) -> None:
    values = tuple(getattr(source, attribute) for source in sources)
    duplicates = sorted(value for value in set(values) if values.count(value) > 1)
    if duplicates:
        raise ReferenceValidationError(f"Duplicate {label}: {', '.join(duplicates)}")
