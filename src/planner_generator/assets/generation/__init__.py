from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Optional, Protocol, Tuple

from planner_generator.assets.licensing import validate_png_bytes
from planner_generator.assets.models import (
    AIAssetProvenance,
    AssetDecision,
    AssetRecord,
    AssetSourceType,
    CodeAssetProvenance,
    LicenseEvidence,
    UsageScope,
    VisualPurpose,
)


class ImageGenerator(Protocol):
    def generate(self, prompt: str) -> bytes:
        ...


class CodeVisualGenerator(Protocol):
    def generate(self) -> bytes:
        ...


@dataclass(frozen=True)
class AIAssetGenerationRequest:
    asset_id: str
    provider: str
    model: str
    prompt: str
    generated_on: str
    visual_purpose: VisualPurpose
    allowed_usage: Tuple[UsageScope, ...]
    license_id: str = "generated"
    license_evidence: Optional[LicenseEvidence] = None

    def __post_init__(self) -> None:
        if not isinstance(self.prompt, str) or not self.prompt.strip():
            raise ValueError("AI generation prompt must not be empty.")
        purpose = VisualPurpose(self.visual_purpose)
        if purpose is VisualPurpose.REQUIRED_TEXT:
            raise ValueError("AI generation cannot supply required deterministic text.")
        object.__setattr__(self, "visual_purpose", purpose)
        usage = tuple(UsageScope(item) for item in self.allowed_usage)
        if not usage:
            raise ValueError("AI generation requires at least one allowed usage scope.")
        if len(set(usage)) != len(usage):
            raise ValueError("AI generation usage scopes must be unique.")
        object.__setattr__(self, "allowed_usage", usage)
        if not isinstance(self.license_id, str) or not self.license_id.strip():
            raise ValueError("AI generation requires a declared license identifier.")
        if self.license_evidence is not None and not isinstance(
            self.license_evidence, LicenseEvidence
        ):
            raise TypeError("AI license_evidence must be LicenseEvidence or null.")


@dataclass(frozen=True)
class CodeAssetGenerationRequest:
    asset_id: str
    generator_id: str
    generator_version: str
    generated_on: str
    visual_purpose: VisualPurpose
    allowed_usage: Tuple[UsageScope, ...]

    def __post_init__(self) -> None:
        purpose = VisualPurpose(self.visual_purpose)
        if purpose is VisualPurpose.REQUIRED_TEXT:
            raise ValueError("Generated visual layers cannot supply required text.")
        object.__setattr__(self, "visual_purpose", purpose)
        usage = tuple(UsageScope(item) for item in self.allowed_usage)
        if not usage:
            raise ValueError("Code generation requires at least one allowed usage scope.")
        if len(set(usage)) != len(usage):
            raise ValueError("Code generation usage scopes must be unique.")
        object.__setattr__(self, "allowed_usage", usage)


@dataclass(frozen=True)
class GeneratedAsset:
    record: AssetRecord
    content: bytes


def generate_ai_visual(
    request: AIAssetGenerationRequest,
    generator: ImageGenerator,
) -> GeneratedAsset:
    if not isinstance(request, AIAssetGenerationRequest):
        raise TypeError("request must be an AIAssetGenerationRequest.")
    content = generator.generate(request.prompt)
    _validate_generated_content(content)
    prompt_sha256 = hashlib.sha256(request.prompt.encode("utf-8")).hexdigest()
    output_sha256 = hashlib.sha256(content).hexdigest()
    source_url = "generated://ai/{}/{}".format(request.provider, request.model)
    provenance = AIAssetProvenance(
        provider=request.provider,
        model=request.model,
        prompt_sha256=prompt_sha256,
        generated_on=request.generated_on,
        output_sha256=output_sha256,
        allowed_usage=request.allowed_usage,
    )
    if request.license_evidence is None:
        decision = AssetDecision.REJECTED
        decision_reasons = (
            "AI output is rejected until provider terms and license evidence are recorded.",
        )
    else:
        decision = AssetDecision.NEEDS_REVIEW
        decision_reasons = (
            "AI output requires originality and protected-brand review.",
        )
    record = _generated_record(
        asset_id=request.asset_id,
        source_type=AssetSourceType.AI_GENERATED,
        source_url=source_url,
        creator="{} / {}".format(request.provider, request.model),
        generated_on=request.generated_on,
        content=content,
        visual_purpose=request.visual_purpose,
        allowed_usage=request.allowed_usage,
        ai_provenance=provenance,
        code_provenance=None,
        license_id=request.license_id,
        license_evidence=request.license_evidence,
        decision=decision,
        decision_reasons=decision_reasons,
    )
    return GeneratedAsset(record, content)


def generate_code_visual(
    request: CodeAssetGenerationRequest,
    generator: CodeVisualGenerator,
) -> GeneratedAsset:
    if not isinstance(request, CodeAssetGenerationRequest):
        raise TypeError("request must be a CodeAssetGenerationRequest.")
    content = generator.generate()
    _validate_generated_content(content)
    output_sha256 = hashlib.sha256(content).hexdigest()
    source_url = "generated://code/{}/{}".format(
        request.generator_id, request.generator_version
    )
    provenance = CodeAssetProvenance(
        generator_id=request.generator_id,
        generator_version=request.generator_version,
        generated_on=request.generated_on,
        output_sha256=output_sha256,
    )
    record = _generated_record(
        asset_id=request.asset_id,
        source_type=AssetSourceType.CODE_GENERATED,
        source_url=source_url,
        creator=request.generator_id,
        generated_on=request.generated_on,
        content=content,
        visual_purpose=request.visual_purpose,
        allowed_usage=request.allowed_usage,
        ai_provenance=None,
        code_provenance=provenance,
        license_id="generated",
        license_evidence=None,
        decision=AssetDecision.APPROVED,
        decision_reasons=("Controlled code-generated visual with hash-bound provenance.",),
    )
    return GeneratedAsset(record, content)


def _generated_record(
    *,
    asset_id: str,
    source_type: AssetSourceType,
    source_url: str,
    creator: str,
    generated_on: str,
    content: bytes,
    visual_purpose: VisualPurpose,
    allowed_usage: Tuple[UsageScope, ...],
    ai_provenance: Any,
    code_provenance: Any,
    license_id: str,
    license_evidence: Optional[LicenseEvidence],
    decision: AssetDecision,
    decision_reasons: Tuple[str, ...],
) -> AssetRecord:
    output_sha256 = hashlib.sha256(content).hexdigest()
    evidence = license_evidence
    if evidence is None and source_type is AssetSourceType.CODE_GENERATED:
        evidence_sha256 = hashlib.sha256(
            "{}|{}|{}".format(source_url, generated_on, output_sha256).encode("utf-8")
        ).hexdigest()
        evidence = LicenseEvidence(
            evidence_url="generated://evidence/{}".format(asset_id),
            evidence_sha256=evidence_sha256,
            retrieved_on=generated_on,
            source_verified=True,
            commercial_use=True,
            modification_allowed=True,
            redistribution_allowed=True,
            attribution_required=False,
            attribution_text="",
            attribution_can_be_satisfied=True,
            etsy_compatible=True,
        )
    return AssetRecord(
        schema_version="1.0",
        asset_id=asset_id,
        source_type=source_type,
        source_url=source_url,
        creator=creator,
        license_id=license_id,
        license_evidence=evidence,
        retrieved_on=generated_on,
        content_sha256=output_sha256,
        media_type="image/png",
        size_bytes=len(content),
        relative_path="generated/{}.png".format(asset_id),
        permitted_scopes=allowed_usage,
        products_using=(),
        visual_purpose=visual_purpose,
        cost_cents=0,
        contains_protected_branding=False,
        copied_reference_content=False,
        technical_quality_passed=True,
        decision=decision,
        decision_reasons=decision_reasons,
        ai_provenance=ai_provenance,
        code_provenance=code_provenance,
    )


def _validate_generated_content(content: bytes) -> None:
    if not isinstance(content, bytes) or not content:
        raise ValueError("Image generator must return non-empty bytes.")
    validate_png_bytes(content)


__all__ = (
    "AIAssetGenerationRequest",
    "CodeAssetGenerationRequest",
    "GeneratedAsset",
    "generate_ai_visual",
    "generate_code_visual",
)
