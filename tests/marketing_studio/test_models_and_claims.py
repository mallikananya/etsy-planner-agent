from __future__ import annotations

import dataclasses

import pytest

from planner_generator.campaign.models import VerifiedProductManifest

from .helpers import verified_manifest_dict


def test_verified_product_manifest_is_closed_immutable_and_hash_bound() -> None:
    manifest = VerifiedProductManifest.from_dict(verified_manifest_dict())

    assert manifest.product_name == "Academic Focus Planner"
    assert manifest.verification_decision == "PASS"
    assert len(manifest.pages) == 2
    assert len(manifest.claims) == 3
    with pytest.raises(dataclasses.FrozenInstanceError):
        manifest.product_name = "SEO Renamed Product"  # type: ignore[misc]


def test_verified_manifest_rejects_nonpassing_or_unknown_input() -> None:
    with pytest.raises(ValueError, match="PASS"):
        VerifiedProductManifest.from_dict(
            verified_manifest_dict(verification_decision="REVISE")
        )

    payload = verified_manifest_dict()
    payload["campaign_angle"] = "invented"
    with pytest.raises(ValueError, match="unknown"):
        VerifiedProductManifest.from_dict(payload)


def test_claims_must_match_declared_capability_and_exact_page_hash() -> None:
    payload = verified_manifest_dict()
    payload["claims"][0]["supported_capability"] = "instant_download"
    with pytest.raises(ValueError, match="capability"):
        VerifiedProductManifest.from_dict(payload)

    payload = verified_manifest_dict()
    payload["claims"][0]["evidence"]["artifact_sha256"] = "d" * 64
    with pytest.raises(ValueError, match="artifact_sha256"):
        VerifiedProductManifest.from_dict(payload)


def test_manifest_rejects_duplicate_page_numbers_and_out_of_range_evidence() -> None:
    payload = verified_manifest_dict()
    payload["pages"][1]["page_number"] = 1
    with pytest.raises(ValueError, match="page_number"):
        VerifiedProductManifest.from_dict(payload)


def test_demonstration_sample_content_rejects_scalar_string_coercion() -> None:
    payload = verified_manifest_dict()
    payload["demonstrations"][0]["sample_content"]["schedule"] = "not-an-array"

    with pytest.raises(TypeError, match="arrays of strings"):
        VerifiedProductManifest.from_dict(payload)

    payload = verified_manifest_dict()
    payload["claims"][0]["evidence"]["page_numbers"] = [3]
    with pytest.raises(ValueError, match="page_numbers"):
        VerifiedProductManifest.from_dict(payload)
