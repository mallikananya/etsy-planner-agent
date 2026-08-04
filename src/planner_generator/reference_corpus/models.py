"""Immutable reference-corpus models."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum
import ipaddress
import re
from typing import Any, ClassVar, Dict, Optional, Sequence, Tuple
from urllib.parse import urlparse

from .errors import ReferenceValidationError


SCHEMA_VERSION = "1.0"
MAX_REFERENCE_SOURCES = 200
MAX_REFERENCE_STRING_CHARS = 16_384
_REFERENCE_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")


def _non_empty(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ReferenceValidationError(f"{field_name} must be a non-empty string")
    normalized = value.strip()
    if len(normalized) > MAX_REFERENCE_STRING_CHARS:
        raise ReferenceValidationError(
            f"{field_name} exceeds the {MAX_REFERENCE_STRING_CHARS}-character limit"
        )
    return normalized


def _string_tuple(values: Sequence[object], field_name: str) -> Tuple[str, ...]:
    normalized = tuple(_non_empty(value, field_name) for value in values)
    if not normalized:
        raise ReferenceValidationError(f"{field_name} must contain at least one value")
    if len(set(normalized)) != len(normalized):
        raise ReferenceValidationError(f"{field_name} cannot contain duplicate values")
    return normalized


def _optional_string_tuple(
    values: Sequence[object], field_name: str
) -> Tuple[str, ...]:
    normalized = tuple(_non_empty(value, field_name) for value in values)
    if len(set(normalized)) != len(normalized):
        raise ReferenceValidationError(f"{field_name} cannot contain duplicate values")
    return normalized


def _closed_fields(
    data: Dict[str, Any], required: Sequence[str], model_name: str
) -> None:
    if not isinstance(data, dict):
        raise ReferenceValidationError(f"{model_name} must be a mapping")
    missing = tuple(field for field in required if field not in data)
    if missing:
        raise ReferenceValidationError(
            f"{model_name} is missing required fields: {', '.join(missing)}"
        )
    unexpected = sorted(set(data).difference(required))
    if unexpected:
        raise ReferenceValidationError(
            f"{model_name} contains unknown fields: {', '.join(unexpected)}"
        )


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
        if not _REFERENCE_ID.fullmatch(self.source_id):
            raise ReferenceValidationError(
                "source_id must be a lowercase citation-safe identifier"
            )
        try:
            date.fromisoformat(self.accessed_on)
        except ValueError as error:
            raise ReferenceValidationError(
                "accessed_on must be a valid ISO 8601 calendar date"
            ) from error
        url = _non_empty(self.url, "url")
        parsed = urlparse(url)
        try:
            port = parsed.port
        except ValueError as error:
            raise ReferenceValidationError("url must use a valid HTTPS port") from error
        if (
            parsed.scheme != "https"
            or not parsed.netloc
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or port not in {None, 443}
            or parsed.fragment
        ):
            raise ReferenceValidationError("url must be an absolute https URL")
        host = parsed.hostname.lower().rstrip(".")
        if host == "localhost" or host.endswith(".localhost"):
            raise ReferenceValidationError("url must identify a public HTTPS host")
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            address = None
        if address is not None and not address.is_global:
            raise ReferenceValidationError("url must identify a public HTTPS host")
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
        if len(sources) > MAX_REFERENCE_SOURCES:
            raise ReferenceValidationError(
                f"Reference corpus cannot exceed {MAX_REFERENCE_SOURCES} sources"
            )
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


class AccessStatus(str, Enum):
    """Whether a configured source could be inspected."""

    ACCESSIBLE = "accessible"
    INACCESSIBLE = "inaccessible"


class SourceKind(str, Enum):
    """Supported Phase 2 reference adapter kinds."""

    ETSY_LISTING = "etsy_listing"
    ETSY_SHOP = "etsy_shop"
    PINTEREST = "pinterest"
    PUBLIC_PRODUCT_PAGE = "public_product_page"
    VISUAL_REFERENCE = "visual_reference"
    PUBLIC_DOCUMENT = "public_document"


@dataclass(frozen=True)
class ImageEvidence:
    """Hash-only evidence for inspected reference media.

    Source image bytes and local paths are deliberately absent: reference media
    is evidence for analysis, never an asset candidate.
    """

    url: str
    media_type: str
    sha256: str
    size_bytes: int

    def __post_init__(self) -> None:
        url = _non_empty(self.url, "image url")
        if not url.startswith("https://"):
            raise ReferenceValidationError("image url must use https")
        object.__setattr__(self, "url", url)
        object.__setattr__(self, "media_type", _non_empty(self.media_type, "media_type"))
        digest = _non_empty(self.sha256, "sha256").lower()
        if len(digest) != 64 or any(character not in "0123456789abcdef" for character in digest):
            raise ReferenceValidationError("sha256 must contain 64 lowercase hex characters")
        object.__setattr__(self, "sha256", digest)
        if not isinstance(self.size_bytes, int) or self.size_bytes < 0:
            raise ReferenceValidationError("size_bytes must be a non-negative integer")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "url": self.url,
            "media_type": self.media_type,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ImageEvidence":
        fields = ("url", "media_type", "sha256", "size_bytes")
        _closed_fields(data, fields, "ImageEvidence")
        return cls(**{field: data[field] for field in fields})


@dataclass(frozen=True)
class RetrievalEvidence:
    """Bounded, hash-bound evidence for one retrieval attempt."""

    requested_url: str
    final_url: str
    retrieved_on: str
    access_status: AccessStatus
    status_code: Optional[int]
    media_type: Optional[str]
    content_sha256: Optional[str]
    content_size_bytes: int
    image_evidence: Sequence[ImageEvidence]
    error: Optional[str]

    def __post_init__(self) -> None:
        for field_name in ("requested_url", "final_url"):
            value = _non_empty(getattr(self, field_name), field_name)
            if not value.startswith("https://"):
                raise ReferenceValidationError(f"{field_name} must use https")
            object.__setattr__(self, field_name, value)
        try:
            date.fromisoformat(_non_empty(self.retrieved_on, "retrieved_on"))
        except ValueError as error:
            raise ReferenceValidationError("retrieved_on must be an ISO 8601 date") from error
        object.__setattr__(self, "access_status", AccessStatus(self.access_status))
        if self.status_code is not None and (
            not isinstance(self.status_code, int) or not 100 <= self.status_code <= 599
        ):
            raise ReferenceValidationError("status_code must be a valid HTTP status")
        if self.media_type is not None:
            object.__setattr__(self, "media_type", _non_empty(self.media_type, "media_type"))
        if self.content_sha256 is not None:
            digest = self.content_sha256.lower()
            if len(digest) != 64 or any(
                character not in "0123456789abcdef" for character in digest
            ):
                raise ReferenceValidationError(
                    "content_sha256 must contain 64 lowercase hex characters"
                )
            object.__setattr__(self, "content_sha256", digest)
        if not isinstance(self.content_size_bytes, int) or self.content_size_bytes < 0:
            raise ReferenceValidationError(
                "content_size_bytes must be a non-negative integer"
            )
        object.__setattr__(self, "image_evidence", tuple(self.image_evidence))
        if self.error is not None:
            object.__setattr__(self, "error", _non_empty(self.error, "error"))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "requested_url": self.requested_url,
            "final_url": self.final_url,
            "retrieved_on": self.retrieved_on,
            "access_status": self.access_status.value,
            "status_code": self.status_code,
            "media_type": self.media_type,
            "content_sha256": self.content_sha256,
            "content_size_bytes": self.content_size_bytes,
            "image_evidence": [item.to_dict() for item in self.image_evidence],
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RetrievalEvidence":
        fields = (
            "requested_url",
            "final_url",
            "retrieved_on",
            "access_status",
            "status_code",
            "media_type",
            "content_sha256",
            "content_size_bytes",
            "image_evidence",
            "error",
        )
        _closed_fields(data, fields, "RetrievalEvidence")
        return cls(
            requested_url=data["requested_url"],
            final_url=data["final_url"],
            retrieved_on=data["retrieved_on"],
            access_status=AccessStatus(data["access_status"]),
            status_code=data["status_code"],
            media_type=data["media_type"],
            content_sha256=data["content_sha256"],
            content_size_bytes=data["content_size_bytes"],
            image_evidence=tuple(
                ImageEvidence.from_dict(item) for item in data["image_evidence"]
            ),
            error=data["error"],
        )


@dataclass(frozen=True)
class ProductObservation:
    """Observations about the actual product, never its campaign treatment."""

    modality: str = ""
    architecture: str = ""
    page_families: Sequence[str] = ()
    navigation: Sequence[str] = ()
    formats: Sequence[str] = ()
    breadth: Sequence[str] = ()
    functional_proof: Sequence[str] = ()
    compatibility_proof: Sequence[str] = ()

    def __post_init__(self) -> None:
        for field_name in ("modality", "architecture"):
            value = getattr(self, field_name)
            if not isinstance(value, str):
                raise ReferenceValidationError(f"{field_name} must be a string")
            object.__setattr__(self, field_name, value.strip())
        for field_name in (
            "page_families",
            "navigation",
            "formats",
            "breadth",
            "functional_proof",
            "compatibility_proof",
        ):
            object.__setattr__(
                self,
                field_name,
                _optional_string_tuple(getattr(self, field_name), field_name),
            )

    @property
    def is_empty(self) -> bool:
        return not any(
            (
                self.modality,
                self.architecture,
                self.page_families,
                self.navigation,
                self.formats,
                self.breadth,
                self.functional_proof,
                self.compatibility_proof,
            )
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "modality": self.modality,
            "architecture": self.architecture,
            "page_families": list(self.page_families),
            "navigation": list(self.navigation),
            "formats": list(self.formats),
            "breadth": list(self.breadth),
            "functional_proof": list(self.functional_proof),
            "compatibility_proof": list(self.compatibility_proof),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProductObservation":
        fields = (
            "modality",
            "architecture",
            "page_families",
            "navigation",
            "formats",
            "breadth",
            "functional_proof",
            "compatibility_proof",
        )
        _closed_fields(data, fields, "ProductObservation")
        return cls(**{field: data[field] for field in fields})


@dataclass(frozen=True)
class CampaignObservation:
    """Observations about campaign presentation, separate from product facts."""

    visual_hierarchy: Sequence[str] = ()
    typography: Sequence[str] = ()
    density: str = ""
    coherence: Sequence[str] = ()
    hero_strategy: Sequence[str] = ()
    carousel_strategy: Sequence[str] = ()
    mockup_logic: Sequence[str] = ()
    emotional_proof: Sequence[str] = ()
    abundance_proof: Sequence[str] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.density, str):
            raise ReferenceValidationError("density must be a string")
        object.__setattr__(self, "density", self.density.strip())
        for field_name in (
            "visual_hierarchy",
            "typography",
            "coherence",
            "hero_strategy",
            "carousel_strategy",
            "mockup_logic",
            "emotional_proof",
            "abundance_proof",
        ):
            object.__setattr__(
                self,
                field_name,
                _optional_string_tuple(getattr(self, field_name), field_name),
            )

    @property
    def is_empty(self) -> bool:
        return not any(
            (
                self.visual_hierarchy,
                self.typography,
                self.density,
                self.coherence,
                self.hero_strategy,
                self.carousel_strategy,
                self.mockup_logic,
                self.emotional_proof,
                self.abundance_proof,
            )
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "visual_hierarchy": list(self.visual_hierarchy),
            "typography": list(self.typography),
            "density": self.density,
            "coherence": list(self.coherence),
            "hero_strategy": list(self.hero_strategy),
            "carousel_strategy": list(self.carousel_strategy),
            "mockup_logic": list(self.mockup_logic),
            "emotional_proof": list(self.emotional_proof),
            "abundance_proof": list(self.abundance_proof),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CampaignObservation":
        fields = (
            "visual_hierarchy",
            "typography",
            "density",
            "coherence",
            "hero_strategy",
            "carousel_strategy",
            "mockup_logic",
            "emotional_proof",
            "abundance_proof",
        )
        _closed_fields(data, fields, "CampaignObservation")
        return cls(**{field: data[field] for field in fields})


@dataclass(frozen=True)
class ReferenceRecord:
    """Immutable, bounded Phase 2 analysis of one configured source."""

    source_id: str
    source_kind: SourceKind
    retrieval: RetrievalEvidence
    product: ProductObservation
    campaign: CampaignObservation
    extraction_confidence: float
    reusable_principles: Sequence[str]
    prohibited_elements: Sequence[str]
    topics: Sequence[str] = ()

    def __post_init__(self) -> None:
        source_id = _non_empty(self.source_id, "source_id")
        if not _REFERENCE_ID.fullmatch(source_id):
            raise ReferenceValidationError(
                "source_id must be a lowercase citation-safe identifier"
            )
        object.__setattr__(self, "source_id", source_id)
        object.__setattr__(self, "source_kind", SourceKind(self.source_kind))
        if not isinstance(self.extraction_confidence, (int, float)) or not 0.0 <= float(
            self.extraction_confidence
        ) <= 1.0:
            raise ReferenceValidationError(
                "extraction_confidence must be between zero and one"
            )
        object.__setattr__(self, "extraction_confidence", float(self.extraction_confidence))
        object.__setattr__(
            self,
            "reusable_principles",
            _optional_string_tuple(self.reusable_principles, "reusable_principles"),
        )
        object.__setattr__(
            self,
            "prohibited_elements",
            _optional_string_tuple(self.prohibited_elements, "prohibited_elements"),
        )
        object.__setattr__(
            self, "topics", _optional_string_tuple(self.topics, "topics")
        )

    @property
    def requires_review(self) -> bool:
        return (
            self.retrieval.access_status is AccessStatus.INACCESSIBLE
            or self.extraction_confidence < 0.5
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_id": self.source_id,
            "source_kind": self.source_kind.value,
            "retrieval": self.retrieval.to_dict(),
            "product": self.product.to_dict(),
            "campaign": self.campaign.to_dict(),
            "extraction_confidence": self.extraction_confidence,
            "reusable_principles": list(self.reusable_principles),
            "prohibited_elements": list(self.prohibited_elements),
            "topics": list(self.topics),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ReferenceRecord":
        fields = (
            "source_id",
            "source_kind",
            "retrieval",
            "product",
            "campaign",
            "extraction_confidence",
            "reusable_principles",
            "prohibited_elements",
            "topics",
        )
        _closed_fields(data, fields, "ReferenceRecord")
        return cls(
            source_id=data["source_id"],
            source_kind=SourceKind(data["source_kind"]),
            retrieval=RetrievalEvidence.from_dict(data["retrieval"]),
            product=ProductObservation.from_dict(data["product"]),
            campaign=CampaignObservation.from_dict(data["campaign"]),
            extraction_confidence=data["extraction_confidence"],
            reusable_principles=data["reusable_principles"],
            prohibited_elements=data["prohibited_elements"],
            topics=data["topics"],
        )
