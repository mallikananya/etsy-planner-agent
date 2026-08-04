"""Phase 1 claim-evidence acceptance tests."""

import pytest

from planner_generator.quality.claims import (
    ClaimEvidence,
    EvidenceBindingError,
    verify_claim_evidence,
)


def test_claim_evidence_rejects_a_stale_artifact_digest() -> None:
    evidence = ClaimEvidence(
        claim_id="claim-navigation",
        supported_capability="pdf.navigation",
        product_revision="revision-1",
        spec_sha256="a" * 64,
        artifact_id="customer-pdf",
        artifact_sha256="b" * 64,
        evidence_kind="structural",
    )

    with pytest.raises(EvidenceBindingError, match="artifact_sha256"):
        verify_claim_evidence(
            evidence,
            supported_capability="pdf.navigation",
            product_revision="revision-1",
            spec_sha256="a" * 64,
            artifact_id="customer-pdf",
            artifact_sha256="c" * 64,
        )


def test_claim_evidence_rejects_an_unsupported_product_capability() -> None:
    evidence = ClaimEvidence(
        claim_id="claim-navigation",
        supported_capability="pdf.navigation",
        product_revision="revision-1",
        spec_sha256="a" * 64,
        artifact_id="customer-pdf",
        artifact_sha256="b" * 64,
        evidence_kind="structural",
    )

    with pytest.raises(EvidenceBindingError, match="supported_capability"):
        verify_claim_evidence(
            evidence,
            supported_capability="pdf.navigation",
            product_revision="revision-1",
            spec_sha256="a" * 64,
            artifact_id="customer-pdf",
            artifact_sha256="b" * 64,
            supported_capabilities={"pdf.printable"},
        )
