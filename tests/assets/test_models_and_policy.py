from __future__ import annotations

from dataclasses import FrozenInstanceError, replace

import pytest

from planner_generator.assets.models import (
    AIAssetProvenance,
    AssetDecision,
    AssetRecord,
    AssetSourceType,
    UsageScope,
    VisualPurpose,
)
from planner_generator.assets.policy import evaluate_asset
from .helpers import CONTENT_SHA256, approved_code_record


def test_asset_record_is_immutable_closed_and_round_trips() -> None:
    record = approved_code_record()

    assert AssetRecord.from_dict(record.to_dict()) == record
    with pytest.raises(FrozenInstanceError):
        record.creator = "changed"  # type: ignore[misc]
    with pytest.raises(AttributeError):
        record.permitted_scopes.append(UsageScope.SOURCE_ONLY)  # type: ignore[attr-defined]


def test_complete_zero_cost_code_generated_asset_is_approved() -> None:
    result = evaluate_asset(
        approved_code_record(),
        intended_scope=UsageScope.CUSTOMER_FILE_REDISTRIBUTED,
    )

    assert result.decision is AssetDecision.APPROVED
    assert result.attribution_notice is None


@pytest.mark.parametrize(
    "record, message",
    [
        (
            lambda item: replace(
                item,
                license_evidence=replace(item.license_evidence, source_verified=False),
                decision=AssetDecision.NEEDS_REVIEW,
            ),
            "source",
        ),
        (
            lambda item: replace(
                item,
                license_evidence=replace(item.license_evidence, commercial_use=None),
                decision=AssetDecision.NEEDS_REVIEW,
            ),
            "commercial",
        ),
        (
            lambda item: replace(
                item,
                license_evidence=replace(
                    item.license_evidence,
                    attribution_required=True,
                    attribution_text="Creator Name — CC BY 4.0",
                    attribution_can_be_satisfied=False,
                ),
                decision=AssetDecision.NEEDS_REVIEW,
            ),
            "attribution",
        ),
        (
            lambda item: replace(
                item,
                license_evidence=replace(item.license_evidence, redistribution_allowed=False),
                decision=AssetDecision.NEEDS_REVIEW,
            ),
            "redistribution",
        ),
        (
            lambda item: replace(
                item,
                license_evidence=replace(item.license_evidence, etsy_compatible=False),
                decision=AssetDecision.NEEDS_REVIEW,
            ),
            "Etsy",
        ),
        (
            lambda item: replace(item, contains_protected_branding=True, decision=AssetDecision.NEEDS_REVIEW),
            "branding",
        ),
        (
            lambda item: replace(item, copied_reference_content=True, decision=AssetDecision.NEEDS_REVIEW),
            "reference",
        ),
        (
            lambda item: replace(item, cost_cents=1, decision=AssetDecision.NEEDS_REVIEW),
            "zero-paid",
        ),
        (
            lambda item: replace(
                item,
                source_type=AssetSourceType.REFERENCE_MEDIA,
                source_url="https://example.org/reference-image.jpg",
                decision=AssetDecision.NEEDS_REVIEW,
            ),
            "reference",
        ),
    ],
)
def test_hard_license_and_originality_failures_are_rejected(record, message: str) -> None:
    result = evaluate_asset(
        record(approved_code_record()),
        intended_scope=UsageScope.CUSTOMER_FILE_REDISTRIBUTED,
    )

    assert result.decision is AssetDecision.REJECTED
    assert message.lower() in " ".join(result.reasons).lower()


def test_failed_technical_quality_is_quarantined() -> None:
    result = evaluate_asset(
        replace(approved_code_record(), technical_quality_passed=False, decision=AssetDecision.NEEDS_REVIEW),
        intended_scope=UsageScope.PRODUCT_EMBEDDED,
    )

    assert result.decision is AssetDecision.QUARANTINED


def test_unfinished_technical_review_needs_review_and_cannot_be_approved() -> None:
    result = evaluate_asset(
        replace(approved_code_record(), technical_quality_passed=None, decision=AssetDecision.NEEDS_REVIEW),
        intended_scope=UsageScope.PRODUCT_EMBEDDED,
    )

    assert result.decision is AssetDecision.NEEDS_REVIEW


def test_marketing_only_asset_cannot_enter_customer_or_embedded_scope() -> None:
    record = replace(
        approved_code_record(),
        permitted_scopes=(UsageScope.MARKETING_ONLY,),
        license_evidence=replace(
            approved_code_record().license_evidence,
            redistribution_allowed=False,
        ),
        decision=AssetDecision.APPROVED,
    )

    assert evaluate_asset(record, intended_scope=UsageScope.MARKETING_ONLY).decision is AssetDecision.APPROVED
    assert (
        evaluate_asset(record, intended_scope=UsageScope.CUSTOMER_FILE_REDISTRIBUTED).decision
        is AssetDecision.REJECTED
    )
    assert evaluate_asset(record, intended_scope=UsageScope.PRODUCT_EMBEDDED).decision is AssetDecision.REJECTED


def test_required_attribution_propagates_exactly() -> None:
    record = approved_code_record(
        license_id="CC-BY-4.0",
        license_evidence=replace(
            approved_code_record().license_evidence,
            attribution_required=True,
            attribution_text="Illustration by Example Creator — CC BY 4.0",
        ),
    )

    result = evaluate_asset(record, intended_scope=UsageScope.PRODUCT_EMBEDDED)

    assert result.decision is AssetDecision.APPROVED
    assert result.attribution_notice == "Illustration by Example Creator — CC BY 4.0"


def test_ai_asset_has_hash_bound_provenance_and_cannot_supply_required_text() -> None:
    ai = AIAssetProvenance(
        provider="example-provider",
        model="example-image-model",
        prompt_sha256="c" * 64,
        generated_on="2026-08-03",
        output_sha256=CONTENT_SHA256,
        allowed_usage=(UsageScope.PRODUCT_EMBEDDED,),
        originality_reviewed=True,
        protected_branding_reviewed=True,
    )
    visual = approved_code_record(
        source_type=AssetSourceType.AI_GENERATED,
        source_url="generated://ai/example-provider/example-image-model",
        visual_purpose=VisualPurpose.COVER_MOTIF,
        ai_provenance=ai,
        code_provenance=None,
    )

    assert evaluate_asset(visual, intended_scope=UsageScope.PRODUCT_EMBEDDED).decision is AssetDecision.APPROVED
    unreviewed = replace(
        visual,
        ai_provenance=replace(ai, originality_reviewed=False),
    )
    unreviewed_result = evaluate_asset(
        unreviewed, intended_scope=UsageScope.PRODUCT_EMBEDDED
    )
    assert unreviewed_result.decision is AssetDecision.NEEDS_REVIEW
    assert "originality" in " ".join(unreviewed_result.reasons).lower()
    required_text = replace(
        visual,
        visual_purpose=VisualPurpose.REQUIRED_TEXT,
        decision=AssetDecision.NEEDS_REVIEW,
    )
    result = evaluate_asset(required_text, intended_scope=UsageScope.PRODUCT_EMBEDDED)
    assert result.decision is AssetDecision.REJECTED
    assert "text" in " ".join(result.reasons).lower()


def test_ai_output_hash_mismatch_is_quarantined() -> None:
    ai = AIAssetProvenance(
        provider="example-provider",
        model="example-image-model",
        prompt_sha256="c" * 64,
        generated_on="2026-08-03",
        output_sha256="d" * 64,
        allowed_usage=(UsageScope.PRODUCT_EMBEDDED,),
    )
    record = approved_code_record(
        source_type=AssetSourceType.AI_GENERATED,
        source_url="generated://ai/example-provider/example-image-model",
        ai_provenance=ai,
        code_provenance=None,
        decision=AssetDecision.NEEDS_REVIEW,
    )

    assert evaluate_asset(record, intended_scope=UsageScope.PRODUCT_EMBEDDED).decision is AssetDecision.QUARANTINED


def test_external_assets_require_public_https_source_and_license_evidence() -> None:
    record = approved_code_record(
        source_type=AssetSourceType.PUBLIC_DOMAIN,
        source_url="file:///private/reference.png",
        license_id="CC0-1.0",
        license_evidence=replace(
            approved_code_record().license_evidence,
            evidence_url="http://example.org/license",
        ),
        code_provenance=None,
    )

    result = evaluate_asset(record, intended_scope=UsageScope.PRODUCT_EMBEDDED)

    assert result.decision is AssetDecision.REJECTED
    assert "https" in " ".join(result.reasons).lower()


def test_generated_assets_require_generated_provenance_source_binding() -> None:
    record = approved_code_record(source_url="https://example.org/generated.png")

    result = evaluate_asset(record, intended_scope=UsageScope.PRODUCT_EMBEDDED)

    assert result.decision is AssetDecision.REJECTED
    assert "generated://" in " ".join(result.reasons).lower()
