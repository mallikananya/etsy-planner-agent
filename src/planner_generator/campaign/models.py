from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from types import MappingProxyType
from typing import Any, ClassVar, Dict, Iterable, Mapping, Sequence, Tuple

from planner_generator.quality.evidence import ClaimEvidence


SCHEMA_VERSION = "1.0"
_IDENTIFIER = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _closed(data: Mapping[str, Any], fields: Sequence[str], label: str) -> None:
    if not isinstance(data, Mapping):
        raise TypeError(f"{label} must be a mapping.")
    expected = set(fields)
    missing = expected.difference(data)
    unknown = set(data).difference(expected)
    if missing:
        raise ValueError(f"{label} is missing fields: {', '.join(sorted(missing))}")
    if unknown:
        raise ValueError(f"{label} has unknown fields: {', '.join(sorted(unknown))}")


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string.")
    return value.strip()


def _identifier(value: object, field: str) -> str:
    text = _text(value, field)
    if not _IDENTIFIER.fullmatch(text):
        raise ValueError(f"{field} must be a lowercase path-safe identifier.")
    return text


def _sha(value: object, field: str) -> str:
    text = _text(value, field)
    if not _SHA256.fullmatch(text):
        raise ValueError(f"{field} must be a lowercase SHA-256 digest.")
    return text


def _strings(values: Iterable[object], field: str, *, allow_empty: bool = False) -> Tuple[str, ...]:
    if isinstance(values, (str, bytes)) or not isinstance(values, (list, tuple)):
        raise TypeError(f"{field} must be an array of strings.")
    items = tuple(_text(value, field) for value in values)
    if not items and not allow_empty:
        raise ValueError(f"{field} must not be empty.")
    if len(items) != len(set(items)):
        raise ValueError(f"{field} cannot contain duplicates.")
    return items


def _relative_path(value: object) -> str:
    text = _text(value, "relative_path")
    path = PurePosixPath(text)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("relative_path must remain inside its artifact root.")
    return path.as_posix()


def _freeze_mapping(value: Mapping[str, Iterable[str]], field: str) -> Mapping[str, Tuple[str, ...]]:
    if not isinstance(value, Mapping):
        raise TypeError(f"{field} must be a mapping.")
    frozen = {}
    for key, items in value.items():
        if isinstance(items, (str, bytes)) or not isinstance(items, (list, tuple)):
            raise TypeError(f"{field} values must be arrays of strings.")
        frozen[_identifier(key, f"{field} key")] = tuple(
            _text(item, field) for item in items
        )
    return MappingProxyType(dict(sorted(frozen.items())))


@dataclass(frozen=True)
class ProductPageArtifact:
    artifact_id: str
    page_id: str
    page_number: int
    page_role: str
    template_id: str
    format_id: str
    media_type: str
    relative_path: str
    sha256: str
    width: int
    height: int
    section_ids: Tuple[str, ...]
    visible_text: Tuple[str, ...]

    FIELDS: ClassVar[Tuple[str, ...]] = (
        "artifact_id", "page_id", "page_number", "page_role", "template_id",
        "format_id", "media_type", "relative_path", "sha256", "width", "height",
        "section_ids", "visible_text",
    )

    def __post_init__(self) -> None:
        for field in ("artifact_id", "page_id", "page_role", "template_id", "format_id"):
            object.__setattr__(self, field, _identifier(getattr(self, field), field))
        if isinstance(self.page_number, bool) or not isinstance(self.page_number, int) or self.page_number < 1:
            raise ValueError("page_number must be a positive integer.")
        if self.media_type not in {"image/svg+xml", "image/png"}:
            raise ValueError("Verified product pages must be SVG or PNG images.")
        object.__setattr__(self, "relative_path", _relative_path(self.relative_path))
        object.__setattr__(self, "sha256", _sha(self.sha256, "sha256"))
        if any(isinstance(value, bool) or not isinstance(value, int) or value < 1 for value in (self.width, self.height)):
            raise ValueError("Page dimensions must be positive integers.")
        object.__setattr__(self, "section_ids", _strings(self.section_ids, "section_ids"))
        object.__setattr__(self, "visible_text", _strings(self.visible_text, "visible_text"))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProductPageArtifact":
        _closed(data, cls.FIELDS, "product page artifact")
        return cls(**{field: data[field] for field in cls.FIELDS})

    def to_dict(self) -> Dict[str, Any]:
        return {
            "artifact_id": self.artifact_id,
            "page_id": self.page_id,
            "page_number": self.page_number,
            "page_role": self.page_role,
            "template_id": self.template_id,
            "format_id": self.format_id,
            "media_type": self.media_type,
            "relative_path": self.relative_path,
            "sha256": self.sha256,
            "width": self.width,
            "height": self.height,
            "section_ids": list(self.section_ids),
            "visible_text": list(self.visible_text),
        }


@dataclass(frozen=True)
class VerifiedClaim:
    claim_id: str
    text: str
    supported_capability: str
    evidence: ClaimEvidence

    def __post_init__(self) -> None:
        object.__setattr__(self, "claim_id", _identifier(self.claim_id, "claim_id"))
        object.__setattr__(self, "text", _text(self.text, "claim text"))
        object.__setattr__(
            self, "supported_capability", _identifier(self.supported_capability, "supported_capability")
        )
        if not isinstance(self.evidence, ClaimEvidence):
            raise TypeError("evidence must be ClaimEvidence.")
        if self.evidence.claim_id != self.claim_id:
            raise ValueError("Claim evidence claim_id does not match the listing claim.")
        if self.evidence.supported_capability != self.supported_capability:
            raise ValueError("Claim evidence capability does not match the listing claim.")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "VerifiedClaim":
        fields = ("claim_id", "text", "supported_capability", "evidence")
        _closed(data, fields, "verified claim")
        return cls(
            claim_id=data["claim_id"],
            text=data["text"],
            supported_capability=data["supported_capability"],
            evidence=ClaimEvidence.from_dict(dict(data["evidence"])),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "text": self.text,
            "supported_capability": self.supported_capability,
            "evidence": self.evidence.to_dict(),
        }


@dataclass(frozen=True)
class BuyerProfile:
    audience: str
    primary_outcome: str
    niche_terms: Tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "audience", _text(self.audience, "buyer audience"))
        object.__setattr__(self, "primary_outcome", _text(self.primary_outcome, "primary_outcome"))
        object.__setattr__(self, "niche_terms", _strings(self.niche_terms, "niche_terms"))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "BuyerProfile":
        fields = ("audience", "primary_outcome", "niche_terms")
        _closed(data, fields, "buyer profile")
        return cls(data["audience"], data["primary_outcome"], tuple(data["niche_terms"]))

    def to_dict(self) -> Dict[str, Any]:
        return {"audience": self.audience, "primary_outcome": self.primary_outcome, "niche_terms": list(self.niche_terms)}


@dataclass(frozen=True)
class DemonstrationRequest:
    demonstration_id: str
    source_page_id: str
    sample_content: Mapping[str, Tuple[str, ...]]

    def __post_init__(self) -> None:
        object.__setattr__(self, "demonstration_id", _identifier(self.demonstration_id, "demonstration_id"))
        object.__setattr__(self, "source_page_id", _identifier(self.source_page_id, "source_page_id"))
        object.__setattr__(self, "sample_content", _freeze_mapping(self.sample_content, "sample_content"))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DemonstrationRequest":
        fields = ("demonstration_id", "source_page_id", "sample_content")
        _closed(data, fields, "demonstration request")
        return cls(data["demonstration_id"], data["source_page_id"], data["sample_content"])

    def to_dict(self) -> Dict[str, Any]:
        return {
            "demonstration_id": self.demonstration_id,
            "source_page_id": self.source_page_id,
            "sample_content": {key: list(values) for key, values in self.sample_content.items()},
        }


@dataclass(frozen=True)
class VerifiedProductManifest:
    schema_version: str
    manifest_kind: str
    verification_decision: str
    product_id: str
    product_name: str
    brand_name: str
    revision: str
    run_id: str
    spec_sha256: str
    artifact_manifest_sha256: str
    quality_report_sha256: str
    capabilities: Tuple[str, ...]
    formats: Tuple[str, ...]
    pages: Tuple[ProductPageArtifact, ...]
    claims: Tuple[VerifiedClaim, ...]
    marketing_asset_ids: Tuple[str, ...]
    buyer: BuyerProfile
    demonstrations: Tuple[DemonstrationRequest, ...]

    FIELDS: ClassVar[Tuple[str, ...]] = (
        "schema_version", "manifest_kind", "verification_decision", "product_id",
        "product_name", "brand_name", "revision", "run_id", "spec_sha256",
        "artifact_manifest_sha256", "quality_report_sha256", "capabilities", "formats",
        "pages", "claims", "marketing_asset_ids", "buyer", "demonstrations",
    )

    def __post_init__(self) -> None:
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("Unsupported verified product manifest schema_version.")
        if self.manifest_kind not in {"verified_product", "verified_product_fixture"}:
            raise ValueError("manifest_kind must identify a verified product or fixture.")
        if self.verification_decision != "PASS":
            raise ValueError("Phase 5 accepts only verification_decision=PASS.")
        for field in ("product_id", "revision", "run_id"):
            object.__setattr__(self, field, _identifier(getattr(self, field), field))
        object.__setattr__(self, "product_name", _text(self.product_name, "product_name"))
        object.__setattr__(self, "brand_name", _text(self.brand_name, "brand_name"))
        for field in ("spec_sha256", "artifact_manifest_sha256", "quality_report_sha256"):
            object.__setattr__(self, field, _sha(getattr(self, field), field))
        object.__setattr__(self, "capabilities", _strings(self.capabilities, "capabilities"))
        object.__setattr__(self, "formats", _strings(self.formats, "formats"))
        pages = tuple(self.pages)
        claims = tuple(self.claims)
        requests = tuple(self.demonstrations)
        if not pages or len(pages) > 400:
            raise ValueError("Verified manifests require between 1 and 400 page artifacts.")
        if any(not isinstance(item, ProductPageArtifact) for item in pages):
            raise TypeError("pages must contain ProductPageArtifact values.")
        _require_unique((item.artifact_id for item in pages), "artifact_id")
        _require_unique((item.page_id for item in pages), "page_id")
        _require_unique((str(item.page_number) for item in pages), "page_number")
        if set(item.format_id for item in pages) != set(self.formats):
            raise ValueError("Manifest formats must exactly match page artifact formats.")
        if any(not isinstance(item, VerifiedClaim) for item in claims):
            raise TypeError("claims must contain VerifiedClaim values.")
        if not claims:
            raise ValueError("Verified manifests require claim evidence for marketing.")
        _require_unique((item.claim_id for item in claims), "claim_id")
        if any(not isinstance(item, DemonstrationRequest) for item in requests):
            raise TypeError("demonstrations must contain DemonstrationRequest values.")
        _require_unique((item.demonstration_id for item in requests), "demonstration_id")
        object.__setattr__(self, "marketing_asset_ids", _strings(self.marketing_asset_ids, "marketing_asset_ids", allow_empty=True))
        if not isinstance(self.buyer, BuyerProfile):
            raise TypeError("buyer must be a BuyerProfile.")
        object.__setattr__(self, "pages", tuple(sorted(pages, key=lambda item: item.page_number)))
        object.__setattr__(self, "claims", tuple(sorted(claims, key=lambda item: item.claim_id)))
        object.__setattr__(self, "demonstrations", tuple(sorted(requests, key=lambda item: item.demonstration_id)))
        self._validate_bindings()

    def _validate_bindings(self) -> None:
        page_by_artifact = {item.artifact_id: item for item in self.pages}
        page_by_id = {item.page_id: item for item in self.pages}
        page_numbers = {item.page_number for item in self.pages}
        for claim in self.claims:
            evidence = claim.evidence
            if claim.supported_capability not in self.capabilities:
                raise ValueError(f"Claim '{claim.claim_id}' uses an undeclared capability.")
            if evidence.product_revision != self.revision or evidence.spec_sha256 != self.spec_sha256:
                raise ValueError(f"Claim '{claim.claim_id}' evidence is bound to a different product revision.")
            page = page_by_artifact.get(evidence.artifact_id)
            if page is None:
                raise ValueError(f"Claim '{claim.claim_id}' evidence references an unknown artifact.")
            if page.sha256 != evidence.artifact_sha256:
                raise ValueError(f"Claim '{claim.claim_id}' evidence artifact_sha256 does not match the page.")
            if not set(evidence.page_numbers).issubset(page_numbers):
                raise ValueError(f"Claim '{claim.claim_id}' evidence page_numbers exceed the manifest.")
        for request in self.demonstrations:
            page = page_by_id.get(request.source_page_id)
            if page is None:
                raise ValueError(f"Demonstration '{request.demonstration_id}' uses an unknown page.")
            absent = set(request.sample_content).difference(page.section_ids)
            if absent:
                raise ValueError(
                    f"Demonstration '{request.demonstration_id}' adds section(s) absent from the customer page: {', '.join(sorted(absent))}."
                )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "VerifiedProductManifest":
        _closed(data, cls.FIELDS, "verified product manifest")
        return cls(
            schema_version=data["schema_version"],
            manifest_kind=data["manifest_kind"],
            verification_decision=data["verification_decision"],
            product_id=data["product_id"],
            product_name=data["product_name"],
            brand_name=data["brand_name"],
            revision=data["revision"],
            run_id=data["run_id"],
            spec_sha256=data["spec_sha256"],
            artifact_manifest_sha256=data["artifact_manifest_sha256"],
            quality_report_sha256=data["quality_report_sha256"],
            capabilities=tuple(data["capabilities"]),
            formats=tuple(data["formats"]),
            pages=tuple(ProductPageArtifact.from_dict(item) for item in data["pages"]),
            claims=tuple(VerifiedClaim.from_dict(item) for item in data["claims"]),
            marketing_asset_ids=tuple(data["marketing_asset_ids"]),
            buyer=BuyerProfile.from_dict(data["buyer"]),
            demonstrations=tuple(DemonstrationRequest.from_dict(item) for item in data["demonstrations"]),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "manifest_kind": self.manifest_kind,
            "verification_decision": self.verification_decision,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "brand_name": self.brand_name,
            "revision": self.revision,
            "run_id": self.run_id,
            "spec_sha256": self.spec_sha256,
            "artifact_manifest_sha256": self.artifact_manifest_sha256,
            "quality_report_sha256": self.quality_report_sha256,
            "capabilities": list(self.capabilities),
            "formats": list(self.formats),
            "pages": [item.to_dict() for item in self.pages],
            "claims": [item.to_dict() for item in self.claims],
            "marketing_asset_ids": list(self.marketing_asset_ids),
            "buyer": self.buyer.to_dict(),
            "demonstrations": [item.to_dict() for item in self.demonstrations],
        }

    def page(self, page_id: str) -> ProductPageArtifact:
        for page in self.pages:
            if page.page_id == page_id:
                return page
        raise KeyError(page_id)

    def claim(self, claim_id: str) -> VerifiedClaim:
        for claim in self.claims:
            if claim.claim_id == claim_id:
                return claim
        raise KeyError(claim_id)


@dataclass(frozen=True)
class MarketingAttempt:
    attempt: int
    campaign_id: str

    def __post_init__(self) -> None:
        if isinstance(self.attempt, bool) or not isinstance(self.attempt, int) or self.attempt < 1:
            raise ValueError("attempt must be a positive integer.")
        object.__setattr__(self, "campaign_id", _identifier(self.campaign_id, "campaign_id"))


@dataclass(frozen=True)
class SlideBrief:
    order: int
    slide_type: str
    buyer_question: str
    primary_message: str
    verified_claim_id: str
    visible_proof_artifact_id: str
    emotional_or_functional_purpose: str
    selected_mockup_id: str
    composition_template: str
    copy_limit: int
    thumbnail_safe_region: Tuple[float, float, float, float]

    def __post_init__(self) -> None:
        if isinstance(self.order, bool) or not isinstance(self.order, int) or self.order < 1:
            raise ValueError("Slide order must be positive.")
        for field in ("slide_type", "verified_claim_id", "visible_proof_artifact_id", "selected_mockup_id", "composition_template"):
            object.__setattr__(self, field, _identifier(getattr(self, field), field))
        for field in ("buyer_question", "primary_message", "emotional_or_functional_purpose"):
            object.__setattr__(self, field, _text(getattr(self, field), field))
        if not isinstance(self.copy_limit, int) or self.copy_limit < 20 or len(self.primary_message) > self.copy_limit:
            raise ValueError("Slide primary message exceeds its copy limit.")
        bounds = tuple(float(item) for item in self.thumbnail_safe_region)
        if len(bounds) != 4 or any(not math.isfinite(item) for item in bounds):
            raise ValueError("thumbnail_safe_region must contain four finite values.")
        if bounds[0] < 0 or bounds[1] < 0 or bounds[2] <= 0 or bounds[3] <= 0 or bounds[0] + bounds[2] > 1 or bounds[1] + bounds[3] > 1:
            raise ValueError("thumbnail_safe_region must fit normalized slide coordinates.")
        object.__setattr__(self, "thumbnail_safe_region", bounds)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "order": self.order,
            "slide_type": self.slide_type,
            "buyer_question": self.buyer_question,
            "primary_message": self.primary_message,
            "verified_claim_id": self.verified_claim_id,
            "visible_proof_artifact_id": self.visible_proof_artifact_id,
            "emotional_or_functional_purpose": self.emotional_or_functional_purpose,
            "selected_mockup_id": self.selected_mockup_id,
            "composition_template": self.composition_template,
            "copy_limit": self.copy_limit,
            "thumbnail_safe_region": list(self.thumbnail_safe_region),
        }


@dataclass(frozen=True)
class CampaignPlan:
    campaign_id: str
    product_id: str
    product_name: str
    mockups: Tuple[Any, ...]
    slides: Tuple[SlideBrief, ...]
    palette: Tuple[str, ...]
    quality_standard_id: str
    schema_version: str = SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("Unsupported campaign schema_version.")
        object.__setattr__(self, "campaign_id", _identifier(self.campaign_id, "campaign_id"))
        object.__setattr__(self, "product_id", _identifier(self.product_id, "product_id"))
        object.__setattr__(self, "product_name", _text(self.product_name, "product_name"))
        object.__setattr__(self, "mockups", tuple(self.mockups))
        palette = tuple(self.palette)
        if not palette or any(not isinstance(item, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", item) for item in palette):
            raise ValueError("Campaign palette must contain hexadecimal colors.")
        object.__setattr__(self, "palette", palette)
        object.__setattr__(self, "quality_standard_id", _identifier(self.quality_standard_id, "quality_standard_id"))
        slides = tuple(self.slides)
        if not slides:
            raise ValueError("Campaigns require at least one slide.")
        _require_unique((str(item.order) for item in slides), "slide order")
        object.__setattr__(self, "slides", tuple(sorted(slides, key=lambda item: item.order)))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "campaign_id": self.campaign_id,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "mockups": [item.to_dict() for item in self.mockups],
            "slides": [item.to_dict() for item in self.slides],
            "palette": list(self.palette),
            "quality_standard_id": self.quality_standard_id,
        }


def _require_unique(values: Iterable[str], field: str) -> None:
    items = tuple(values)
    if len(items) != len(set(items)):
        raise ValueError(f"Duplicate {field} values are not allowed.")
