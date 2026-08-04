from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from planner_generator.reference_corpus.models import (
    AccessStatus,
    CampaignObservation,
    ProductObservation,
    ReferenceRecord,
    RetrievalEvidence,
    SourceKind,
)


def test_phase2_reference_records_are_immutable_and_round_trip() -> None:
    evidence = RetrievalEvidence(
        requested_url="https://example.org/product",
        final_url="https://example.org/product",
        retrieved_on="2026-08-03",
        access_status=AccessStatus.ACCESSIBLE,
        status_code=200,
        media_type="text/html",
        content_sha256="a" * 64,
        content_size_bytes=12,
        image_evidence=(),
        error=None,
    )
    record = ReferenceRecord(
        source_id="example-product",
        source_kind=SourceKind.PUBLIC_PRODUCT_PAGE,
        retrieval=evidence,
        product=ProductObservation(
            modality="printable_pdf",
            architecture="guided_workbook",
            page_families=("reflection", "notes"),
            navigation=("section sequence",),
            formats=("PDF",),
            breadth=("two page families",),
            functional_proof=("inside-page evidence",),
            compatibility_proof=("print format stated",),
        ),
        campaign=CampaignObservation(
            visual_hierarchy=("cover-led hierarchy",),
            typography=("serif and sans contrast",),
            density="low",
            coherence=("restrained palette",),
            hero_strategy=("cover-led hero",),
            carousel_strategy=("inside-page sequence",),
            mockup_logic=("contextual mockup",),
            emotional_proof=("calm tone",),
            abundance_proof=("page-family overview",),
        ),
        extraction_confidence=0.9,
        reusable_principles=("Show representative inside pages.",),
        prohibited_elements=("Do not copy source wording or imagery.",),
    )

    assert ReferenceRecord.from_dict(record.to_dict()) == record
    with pytest.raises(FrozenInstanceError):
        record.extraction_confidence = 0.1  # type: ignore[misc]
    with pytest.raises(AttributeError):
        record.product.page_families.append("copied")  # type: ignore[attr-defined]


def test_reference_record_never_serializes_reusable_source_bytes_or_local_asset_paths() -> None:
    record_fields = set(ReferenceRecord.__dataclass_fields__)
    evidence_fields = set(RetrievalEvidence.__dataclass_fields__)

    assert record_fields.isdisjoint({"content", "html", "image_bytes", "asset_path", "relative_path"})
    assert evidence_fields.isdisjoint({"content", "html", "image_bytes", "asset_path", "relative_path"})
