from __future__ import annotations

import hashlib

import pytest

from planner_generator.assets.generation import (
    AIAssetGenerationRequest,
    CodeAssetGenerationRequest,
    generate_ai_visual,
    generate_code_visual,
)
from planner_generator.assets.models import (
    AssetDecision,
    AssetSourceType,
    LicenseEvidence,
    UsageScope,
    VisualPurpose,
)
from .helpers import CONTENT


class FakeImageGenerator:
    def generate(self, prompt: str) -> bytes:
        assert prompt == "abstract clay botanical lines; no typography"
        return CONTENT


class FakeCodeGenerator:
    def generate(self) -> bytes:
        return CONTENT


def test_controlled_ai_generation_records_prompt_and_output_hash_without_using_ai_for_text() -> None:
    request = AIAssetGenerationRequest(
        asset_id="ai-cover-motif",
        provider="fixture-provider",
        model="fixture-image-model",
        prompt="abstract clay botanical lines; no typography",
        generated_on="2026-08-03",
        visual_purpose=VisualPurpose.COVER_MOTIF,
        allowed_usage=(UsageScope.PRODUCT_EMBEDDED, UsageScope.MARKETING_ONLY),
    )

    generated = generate_ai_visual(request, FakeImageGenerator())

    assert generated.record.source_type is AssetSourceType.AI_GENERATED
    assert generated.record.ai_provenance is not None
    assert generated.record.ai_provenance.prompt_sha256 == hashlib.sha256(request.prompt.encode()).hexdigest()
    assert generated.record.ai_provenance.output_sha256 == hashlib.sha256(generated.content).hexdigest()
    assert request.prompt not in str(generated.record.to_dict())
    assert generated.record.visual_purpose is not VisualPurpose.REQUIRED_TEXT
    assert generated.record.decision is AssetDecision.REJECTED
    assert generated.record.license_evidence is None


def test_ai_generation_with_explicit_provider_terms_still_requires_visual_review() -> None:
    evidence = LicenseEvidence(
        evidence_url="generated://evidence/ai-cover-motif",
        evidence_sha256="a" * 64,
        retrieved_on="2026-08-03",
        source_verified=True,
        commercial_use=True,
        modification_allowed=True,
        redistribution_allowed=True,
        attribution_required=False,
        attribution_text="",
        attribution_can_be_satisfied=True,
        etsy_compatible=True,
    )
    request = AIAssetGenerationRequest(
        asset_id="ai-cover-motif",
        provider="fixture-provider",
        model="fixture-image-model",
        prompt="abstract clay botanical lines; no typography",
        generated_on="2026-08-03",
        visual_purpose=VisualPurpose.COVER_MOTIF,
        allowed_usage=(UsageScope.PRODUCT_EMBEDDED,),
        license_evidence=evidence,
    )

    generated = generate_ai_visual(request, FakeImageGenerator())

    assert generated.record.decision is AssetDecision.NEEDS_REVIEW
    assert generated.record.license_evidence is evidence


def test_controlled_code_generation_records_generator_and_output_provenance() -> None:
    request = CodeAssetGenerationRequest(
        asset_id="code-cover-motif",
        generator_id="botanical-lines",
        generator_version="1.2.0",
        generated_on="2026-08-03",
        visual_purpose=VisualPurpose.ORNAMENT,
        allowed_usage=(UsageScope.PRODUCT_EMBEDDED,),
    )

    generated = generate_code_visual(request, FakeCodeGenerator())

    assert generated.record.source_type is AssetSourceType.CODE_GENERATED
    assert generated.record.code_provenance is not None
    assert generated.record.code_provenance.generator_id == "botanical-lines"
    assert generated.record.code_provenance.output_sha256 == hashlib.sha256(
        CONTENT
    ).hexdigest()


@pytest.mark.parametrize(
    "factory",
    [
        lambda: AIAssetGenerationRequest(
            "asset", "provider", "model", "", "2026-08-03", VisualPurpose.ICON, (UsageScope.PRODUCT_EMBEDDED,)
        ),
        lambda: AIAssetGenerationRequest(
            "asset", "provider", "model", "prompt", "2026-08-03", VisualPurpose.REQUIRED_TEXT, (UsageScope.PRODUCT_EMBEDDED,)
        ),
        lambda: AIAssetGenerationRequest(
            "asset", "provider", "model", "prompt", "2026-08-03", VisualPurpose.ICON, ()
        ),
        lambda: AIAssetGenerationRequest(
            "asset", "provider", "model", "prompt", "2026-08-03", VisualPurpose.ICON, (UsageScope.PRODUCT_EMBEDDED, UsageScope.PRODUCT_EMBEDDED)
        ),
        lambda: CodeAssetGenerationRequest(
            "asset", "generator", "1", "2026-08-03", VisualPurpose.REQUIRED_TEXT, (UsageScope.PRODUCT_EMBEDDED,)
        ),
        lambda: CodeAssetGenerationRequest(
            "asset", "generator", "1", "2026-08-03", VisualPurpose.ICON, ()
        ),
        lambda: CodeAssetGenerationRequest(
            "asset", "generator", "1", "2026-08-03", VisualPurpose.ICON, (UsageScope.PRODUCT_EMBEDDED, UsageScope.PRODUCT_EMBEDDED)
        ),
    ],
)
def test_generation_requests_reject_text_empty_and_duplicate_inputs(factory) -> None:
    with pytest.raises(ValueError):
        factory()


def test_generation_rejects_wrong_request_types_and_invalid_png_output() -> None:
    with pytest.raises(TypeError):
        generate_ai_visual(object(), FakeImageGenerator())
    with pytest.raises(TypeError):
        generate_code_visual(object(), FakeCodeGenerator())

    class InvalidGenerator:
        def generate(self, *args) -> bytes:
            return b"not-a-png"

    request = AIAssetGenerationRequest(
        "asset",
        "provider",
        "model",
        "visual only",
        "2026-08-03",
        VisualPurpose.ICON,
        (UsageScope.PRODUCT_EMBEDDED,),
    )
    with pytest.raises(ValueError, match="PNG"):
        generate_ai_visual(request, InvalidGenerator())
