from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from enum import Enum
from pathlib import PurePosixPath
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple


ASSET_SCHEMA_VERSION = "1.0"
_IDENTIFIER = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MEDIA_TYPE = re.compile(
    r"^[a-z0-9][a-z0-9!#$&^_.+-]*/[a-z0-9][a-z0-9!#$&^_.+-]*$"
)


class AssetDecision(str, Enum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    QUARANTINED = "QUARANTINED"
    NEEDS_REVIEW = "NEEDS_REVIEW"


class AssetSourceType(str, Enum):
    CODE_GENERATED = "code_generated"
    AI_GENERATED = "ai_generated"
    PUBLIC_DOMAIN = "public_domain"
    OPEN_SOURCE = "open_source"
    FREE_COMMERCIAL_USE = "free_commercial_use"
    USER_PROVIDED = "user_provided"
    REFERENCE_MEDIA = "reference_media"


class UsageScope(str, Enum):
    CUSTOMER_FILE_REDISTRIBUTED = "customer_file_redistributed"
    PRODUCT_EMBEDDED = "product_embedded"
    MARKETING_ONLY = "marketing_only"
    SOURCE_ONLY = "source_only"


class VisualPurpose(str, Enum):
    COVER_MOTIF = "cover_motif"
    ILLUSTRATION = "illustration"
    ICON = "icon"
    STICKER = "sticker"
    TEXTURE = "texture"
    ORNAMENT = "ornament"
    LIFESTYLE_BACKGROUND = "lifestyle_background"
    REQUIRED_TEXT = "required_text"


def _closed_fields(
    data: Mapping[str, Any],
    required: Sequence[str],
    label: str,
) -> None:
    if not isinstance(data, Mapping):
        raise TypeError("{} must be a mapping.".format(label))
    expected = set(required)
    actual = set(data)
    missing = expected - actual
    unexpected = actual - expected
    if missing:
        raise ValueError(
            "Missing {} field(s): {}".format(label, ", ".join(sorted(missing)))
        )
    if unexpected:
        raise ValueError(
            "Unexpected {} field(s): {}".format(
                label, ", ".join(sorted(unexpected))
            )
        )


def _identifier(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError("{} must be a lowercase path-safe identifier.".format(field_name))
    return value


def _sha256(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise ValueError("{} must be a lowercase SHA-256 digest.".format(field_name))
    return value


def _iso_date(value: str, field_name: str) -> str:
    if not isinstance(value, str):
        raise TypeError("{} must be an ISO date string.".format(field_name))
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("{} must be an ISO date string.".format(field_name)) from exc
    if parsed.isoformat() != value:
        raise ValueError("{} must use canonical YYYY-MM-DD format.".format(field_name))
    return value


def _optional_bool(value: Optional[bool], field_name: str) -> Optional[bool]:
    if value is not None and not isinstance(value, bool):
        raise TypeError("{} must be a boolean or null.".format(field_name))
    return value


def _relative_path(value: str) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError("relative_path must be a POSIX relative path.")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("relative_path must remain inside the asset registry root.")
    return path.as_posix()


def _enum_tuple(values, enum_type, field_name: str):
    items = tuple(enum_type(item) for item in values)
    if len(set(items)) != len(items):
        raise ValueError("Duplicate {} values are not allowed.".format(field_name))
    return items


@dataclass(frozen=True)
class LicenseEvidence:
    evidence_url: str
    evidence_sha256: str
    retrieved_on: str
    source_verified: bool
    commercial_use: Optional[bool]
    modification_allowed: Optional[bool]
    redistribution_allowed: Optional[bool]
    attribution_required: bool
    attribution_text: str
    attribution_can_be_satisfied: bool
    etsy_compatible: Optional[bool]

    def __post_init__(self) -> None:
        if not isinstance(self.evidence_url, str):
            raise TypeError("evidence_url must be a string.")
        _sha256(self.evidence_sha256, "evidence_sha256")
        _iso_date(self.retrieved_on, "license evidence retrieved_on")
        for field_name in (
            "source_verified",
            "attribution_required",
            "attribution_can_be_satisfied",
        ):
            if not isinstance(getattr(self, field_name), bool):
                raise TypeError("{} must be a boolean.".format(field_name))
        _optional_bool(self.commercial_use, "commercial_use")
        _optional_bool(self.modification_allowed, "modification_allowed")
        _optional_bool(self.redistribution_allowed, "redistribution_allowed")
        _optional_bool(self.etsy_compatible, "etsy_compatible")
        if not isinstance(self.attribution_text, str):
            raise TypeError("attribution_text must be a string.")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "LicenseEvidence":
        fields = (
            "evidence_url",
            "evidence_sha256",
            "retrieved_on",
            "source_verified",
            "commercial_use",
            "modification_allowed",
            "redistribution_allowed",
            "attribution_required",
            "attribution_text",
            "attribution_can_be_satisfied",
            "etsy_compatible",
        )
        _closed_fields(data, fields, "license evidence")
        return cls(**{field_name: data[field_name] for field_name in fields})

    def to_dict(self) -> Dict[str, Any]:
        return {
            "evidence_url": self.evidence_url,
            "evidence_sha256": self.evidence_sha256,
            "retrieved_on": self.retrieved_on,
            "source_verified": self.source_verified,
            "commercial_use": self.commercial_use,
            "modification_allowed": self.modification_allowed,
            "redistribution_allowed": self.redistribution_allowed,
            "attribution_required": self.attribution_required,
            "attribution_text": self.attribution_text,
            "attribution_can_be_satisfied": self.attribution_can_be_satisfied,
            "etsy_compatible": self.etsy_compatible,
        }


@dataclass(frozen=True)
class AIAssetProvenance:
    provider: str
    model: str
    prompt_sha256: str
    generated_on: str
    output_sha256: str
    allowed_usage: Tuple[UsageScope, ...]
    originality_reviewed: bool = False
    protected_branding_reviewed: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.provider, str) or not self.provider.strip():
            raise ValueError("AI provider must not be empty.")
        if not isinstance(self.model, str) or not self.model.strip():
            raise ValueError("AI model must not be empty.")
        _sha256(self.prompt_sha256, "prompt_sha256")
        _sha256(self.output_sha256, "AI output_sha256")
        _iso_date(self.generated_on, "AI generated_on")
        object.__setattr__(
            self,
            "allowed_usage",
            _enum_tuple(self.allowed_usage, UsageScope, "AI allowed_usage"),
        )
        for field_name in ("originality_reviewed", "protected_branding_reviewed"):
            if not isinstance(getattr(self, field_name), bool):
                raise TypeError("{} must be a boolean.".format(field_name))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AIAssetProvenance":
        fields = (
            "provider",
            "model",
            "prompt_sha256",
            "generated_on",
            "output_sha256",
            "allowed_usage",
            "originality_reviewed",
            "protected_branding_reviewed",
        )
        _closed_fields(data, fields, "AI provenance")
        return cls(
            provider=data["provider"],
            model=data["model"],
            prompt_sha256=data["prompt_sha256"],
            generated_on=data["generated_on"],
            output_sha256=data["output_sha256"],
            allowed_usage=tuple(data["allowed_usage"]),
            originality_reviewed=data["originality_reviewed"],
            protected_branding_reviewed=data["protected_branding_reviewed"],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "prompt_sha256": self.prompt_sha256,
            "generated_on": self.generated_on,
            "output_sha256": self.output_sha256,
            "allowed_usage": [item.value for item in self.allowed_usage],
            "originality_reviewed": self.originality_reviewed,
            "protected_branding_reviewed": self.protected_branding_reviewed,
        }


@dataclass(frozen=True)
class CodeAssetProvenance:
    generator_id: str
    generator_version: str
    generated_on: str
    output_sha256: str

    def __post_init__(self) -> None:
        _identifier(self.generator_id, "generator_id")
        if not isinstance(self.generator_version, str) or not self.generator_version.strip():
            raise ValueError("generator_version must not be empty.")
        _iso_date(self.generated_on, "code generated_on")
        _sha256(self.output_sha256, "code output_sha256")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CodeAssetProvenance":
        fields = ("generator_id", "generator_version", "generated_on", "output_sha256")
        _closed_fields(data, fields, "code provenance")
        return cls(**{field_name: data[field_name] for field_name in fields})

    def to_dict(self) -> Dict[str, str]:
        return {
            "generator_id": self.generator_id,
            "generator_version": self.generator_version,
            "generated_on": self.generated_on,
            "output_sha256": self.output_sha256,
        }


@dataclass(frozen=True)
class AssetPolicyResult:
    decision: AssetDecision
    reasons: Tuple[str, ...]
    attribution_notice: Optional[str] = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "decision", AssetDecision(self.decision))
        reasons = tuple(self.reasons)
        if not reasons or any(not isinstance(item, str) or not item for item in reasons):
            raise ValueError("Asset policy results require deterministic reasons.")
        object.__setattr__(self, "reasons", reasons)
        if self.attribution_notice is not None and not isinstance(
            self.attribution_notice, str
        ):
            raise TypeError("attribution_notice must be a string or null.")


@dataclass(frozen=True)
class AssetRecord:
    schema_version: str
    asset_id: str
    source_type: AssetSourceType
    source_url: str
    creator: str
    license_id: str
    license_evidence: Optional[LicenseEvidence]
    retrieved_on: str
    content_sha256: str
    media_type: str
    size_bytes: int
    relative_path: str
    permitted_scopes: Tuple[UsageScope, ...]
    products_using: Tuple[str, ...]
    visual_purpose: VisualPurpose
    cost_cents: int
    contains_protected_branding: bool
    copied_reference_content: bool
    technical_quality_passed: Optional[bool]
    decision: AssetDecision
    decision_reasons: Tuple[str, ...]
    ai_provenance: Optional[AIAssetProvenance]
    code_provenance: Optional[CodeAssetProvenance]

    def __post_init__(self) -> None:
        if self.schema_version != ASSET_SCHEMA_VERSION:
            raise ValueError("Unsupported asset schema_version.")
        _identifier(self.asset_id, "asset_id")
        object.__setattr__(self, "source_type", AssetSourceType(self.source_type))
        for field_name in ("source_url", "creator", "license_id"):
            if not isinstance(getattr(self, field_name), str):
                raise TypeError("{} must be a string.".format(field_name))
        if self.license_evidence is not None and not isinstance(
            self.license_evidence, LicenseEvidence
        ):
            raise TypeError("license_evidence must be LicenseEvidence or null.")
        _iso_date(self.retrieved_on, "retrieved_on")
        _sha256(self.content_sha256, "content_sha256")
        if not isinstance(self.media_type, str) or not _MEDIA_TYPE.fullmatch(self.media_type):
            raise ValueError("media_type must be a valid lowercase media type.")
        if isinstance(self.size_bytes, bool) or not isinstance(self.size_bytes, int) or self.size_bytes < 0:
            raise ValueError("size_bytes must be a non-negative integer.")
        object.__setattr__(self, "relative_path", _relative_path(self.relative_path))
        object.__setattr__(
            self,
            "permitted_scopes",
            _enum_tuple(self.permitted_scopes, UsageScope, "permitted_scopes"),
        )
        products = tuple(self.products_using)
        for product_id in products:
            _identifier(product_id, "product_id")
        if len(set(products)) != len(products):
            raise ValueError("Duplicate products_using values are not allowed.")
        object.__setattr__(self, "products_using", products)
        object.__setattr__(self, "visual_purpose", VisualPurpose(self.visual_purpose))
        if isinstance(self.cost_cents, bool) or not isinstance(self.cost_cents, int) or self.cost_cents < 0:
            raise ValueError("cost_cents must be a non-negative integer.")
        for field_name in ("contains_protected_branding", "copied_reference_content"):
            if not isinstance(getattr(self, field_name), bool):
                raise TypeError("{} must be a boolean.".format(field_name))
        _optional_bool(self.technical_quality_passed, "technical_quality_passed")
        object.__setattr__(self, "decision", AssetDecision(self.decision))
        reasons = tuple(self.decision_reasons)
        if any(not isinstance(item, str) or not item for item in reasons):
            raise ValueError("decision_reasons must contain non-empty strings.")
        object.__setattr__(self, "decision_reasons", reasons)
        if self.ai_provenance is not None and not isinstance(
            self.ai_provenance, AIAssetProvenance
        ):
            raise TypeError("ai_provenance must be AIAssetProvenance or null.")
        if self.code_provenance is not None and not isinstance(
            self.code_provenance, CodeAssetProvenance
        ):
            raise TypeError("code_provenance must be CodeAssetProvenance or null.")
        if self.decision is AssetDecision.APPROVED and (
            self.license_evidence is None
            or not self.source_url.strip()
            or not self.creator.strip()
            or not self.license_id.strip()
        ):
            raise ValueError(
                "Every approved asset requires source and license evidence."
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AssetRecord":
        fields = (
            "schema_version",
            "asset_id",
            "source_type",
            "source_url",
            "creator",
            "license_id",
            "license_evidence",
            "retrieved_on",
            "content_sha256",
            "media_type",
            "size_bytes",
            "relative_path",
            "permitted_scopes",
            "products_using",
            "visual_purpose",
            "cost_cents",
            "contains_protected_branding",
            "copied_reference_content",
            "technical_quality_passed",
            "decision",
            "decision_reasons",
            "ai_provenance",
            "code_provenance",
        )
        _closed_fields(data, fields, "asset record")
        return cls(
            schema_version=data["schema_version"],
            asset_id=data["asset_id"],
            source_type=AssetSourceType(data["source_type"]),
            source_url=data["source_url"],
            creator=data["creator"],
            license_id=data["license_id"],
            license_evidence=(
                LicenseEvidence.from_dict(data["license_evidence"])
                if data["license_evidence"] is not None
                else None
            ),
            retrieved_on=data["retrieved_on"],
            content_sha256=data["content_sha256"],
            media_type=data["media_type"],
            size_bytes=data["size_bytes"],
            relative_path=data["relative_path"],
            permitted_scopes=tuple(data["permitted_scopes"]),
            products_using=tuple(data["products_using"]),
            visual_purpose=VisualPurpose(data["visual_purpose"]),
            cost_cents=data["cost_cents"],
            contains_protected_branding=data["contains_protected_branding"],
            copied_reference_content=data["copied_reference_content"],
            technical_quality_passed=data["technical_quality_passed"],
            decision=AssetDecision(data["decision"]),
            decision_reasons=tuple(data["decision_reasons"]),
            ai_provenance=(
                AIAssetProvenance.from_dict(data["ai_provenance"])
                if data["ai_provenance"] is not None
                else None
            ),
            code_provenance=(
                CodeAssetProvenance.from_dict(data["code_provenance"])
                if data["code_provenance"] is not None
                else None
            ),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "asset_id": self.asset_id,
            "source_type": self.source_type.value,
            "source_url": self.source_url,
            "creator": self.creator,
            "license_id": self.license_id,
            "license_evidence": (
                self.license_evidence.to_dict()
                if self.license_evidence is not None
                else None
            ),
            "retrieved_on": self.retrieved_on,
            "content_sha256": self.content_sha256,
            "media_type": self.media_type,
            "size_bytes": self.size_bytes,
            "relative_path": self.relative_path,
            "permitted_scopes": [item.value for item in self.permitted_scopes],
            "products_using": list(self.products_using),
            "visual_purpose": self.visual_purpose.value,
            "cost_cents": self.cost_cents,
            "contains_protected_branding": self.contains_protected_branding,
            "copied_reference_content": self.copied_reference_content,
            "technical_quality_passed": self.technical_quality_passed,
            "decision": self.decision.value,
            "decision_reasons": list(self.decision_reasons),
            "ai_provenance": (
                self.ai_provenance.to_dict() if self.ai_provenance is not None else None
            ),
            "code_provenance": (
                self.code_provenance.to_dict()
                if self.code_provenance is not None
                else None
            ),
        }
