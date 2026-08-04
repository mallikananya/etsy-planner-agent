from dataclasses import FrozenInstanceError

import pytest

from planner_generator.quality import (
    ClaimEvidence,
    EvidenceBindingError,
    verify_claim_evidence,
    verify_claim_evidence_against_artifact,
)


SPEC_HASH = "a" * 64
ARTIFACT_HASH = "b" * 64


def evidence() -> ClaimEvidence:
    return ClaimEvidence(
        claim_id="claim-clickable-tabs",
        supported_capability="pdf.clickable-tabs",
        product_revision="wellness-v3",
        spec_sha256=SPEC_HASH,
        artifact_id="wellness-letter-pdf",
        artifact_sha256=ARTIFACT_HASH,
        evidence_kind="structural",
        page_numbers=[7, 1],
    )


def test_claim_evidence_is_immutable_and_canonicalizes_page_numbers() -> None:
    claim_evidence = evidence()

    assert claim_evidence.page_numbers == (1, 7)
    with pytest.raises(FrozenInstanceError):
        claim_evidence.product_revision = "wellness-v4"  # type: ignore[misc]


def test_claim_evidence_accepts_only_exact_current_binding() -> None:
    assert verify_claim_evidence(
        evidence(),
        supported_capability="pdf.clickable-tabs",
        product_revision="wellness-v3",
        spec_sha256=SPEC_HASH,
        artifact_id="wellness-letter-pdf",
        artifact_sha256=ARTIFACT_HASH,
    )


@pytest.mark.parametrize(
    ("field", "unrelated_value"),
    [
        ("supported_capability", "pdf.printable"),
        ("product_revision", "wellness-v2"),
        ("spec_sha256", "c" * 64),
        ("artifact_id", "different-artifact"),
        ("artifact_sha256", "d" * 64),
    ],
)
def test_stale_or_unrelated_claim_evidence_fails(field: str, unrelated_value: str) -> None:
    binding = {
        "supported_capability": "pdf.clickable-tabs",
        "product_revision": "wellness-v3",
        "spec_sha256": SPEC_HASH,
        "artifact_id": "wellness-letter-pdf",
        "artifact_sha256": ARTIFACT_HASH,
    }
    binding[field] = unrelated_value

    with pytest.raises(EvidenceBindingError, match=field):
        verify_claim_evidence(evidence(), **binding)


def test_structural_artifact_verification_does_not_require_artifact_import() -> None:
    class ArtifactRecord:
        artifact_id = "wellness-letter-pdf"
        sha256 = ARTIFACT_HASH

    assert verify_claim_evidence_against_artifact(
        evidence(),
        ArtifactRecord(),
        supported_capability="pdf.clickable-tabs",
        product_revision="wellness-v3",
        spec_sha256=SPEC_HASH,
    )


def test_claim_evidence_rejects_non_sha256_values_and_duplicate_pages() -> None:
    values = evidence().to_dict()
    values["artifact_sha256"] = "short"
    values.pop("schema_version")
    with pytest.raises(ValueError, match="artifact_sha256"):
        ClaimEvidence(**values)

    values = evidence().to_dict()
    values["page_numbers"] = [1, 1]
    values.pop("schema_version")
    with pytest.raises(ValueError, match="duplicate"):
        ClaimEvidence(**values)


def test_claim_evidence_round_trips_and_accepts_mapping_artifacts() -> None:
    claim_evidence = ClaimEvidence.from_dict(evidence().to_dict())

    assert claim_evidence == evidence()
    assert verify_claim_evidence_against_artifact(
        claim_evidence,
        {"id": "wellness-letter-pdf", "content_sha256": ARTIFACT_HASH},
        supported_capability="pdf.clickable-tabs",
        product_revision="wellness-v3",
        spec_sha256=SPEC_HASH,
    )


def test_structural_artifact_requires_a_supported_id_and_hash_field() -> None:
    with pytest.raises(EvidenceBindingError, match="missing a supported binding field"):
        verify_claim_evidence_against_artifact(
            evidence(),
            object(),
            supported_capability="pdf.clickable-tabs",
            product_revision="wellness-v3",
            spec_sha256=SPEC_HASH,
        )
