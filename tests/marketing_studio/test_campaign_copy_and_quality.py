from __future__ import annotations

from pathlib import Path

from planner_generator.campaign.loader import load_verified_product_manifest
from planner_generator.campaign.planner import plan_campaign
from planner_generator.copy.engine import generate_listing_copy
from planner_generator.demonstrations.renderer import render_demonstrations
from planner_generator.mockups.composer import compose_mockups
from planner_generator.visual_quality.evaluator import evaluate_campaign

from .helpers import write_verified_fixture


def _campaign(tmp_path: Path):
    manifest_path = write_verified_fixture(tmp_path / "input")
    manifest = load_verified_product_manifest(manifest_path)
    demonstrations = render_demonstrations(
        manifest,
        input_root=manifest_path.parent,
        output_root=tmp_path / "output" / "demonstrations",
    )
    mockups = compose_mockups(
        manifest,
        demonstrations=demonstrations,
        input_root=manifest_path.parent,
        output_root=tmp_path / "output" / "mockups",
    )
    return manifest, plan_campaign(manifest, mockups)


def test_campaign_is_relevant_deterministic_and_each_slide_has_one_proof(
    tmp_path: Path,
) -> None:
    manifest, campaign = _campaign(tmp_path)
    second = plan_campaign(manifest, campaign.mockups)

    assert campaign.to_dict() == second.to_dict()
    assert campaign.product_name == manifest.product_name
    assert campaign.slides[0].slide_type == "hero"
    assert all(brief.primary_message for brief in campaign.slides)
    assert all(brief.verified_claim_id for brief in campaign.slides)
    assert all(brief.visible_proof_artifact_id for brief in campaign.slides)
    assert len({brief.order for brief in campaign.slides}) == len(campaign.slides)


def test_listing_copy_preserves_identity_and_contains_exactly_thirteen_truthful_tags(
    tmp_path: Path,
) -> None:
    manifest, _ = _campaign(tmp_path)
    listing = generate_listing_copy(manifest)

    assert listing.product_name == manifest.product_name
    assert listing.title.startswith(manifest.product_name)
    assert len(listing.tags) == 13
    assert len(set(listing.tags)) == 13
    assert all(len(tag) <= 20 for tag in listing.tags)
    assert set(listing.claim_ids) == {claim.claim_id for claim in manifest.claims}
    assert "Phase 5" not in listing.description
    assert "verified manifest" not in listing.description.lower()


def test_visual_quality_reports_structural_ocr_provenance_and_thumbnail_checks(
    tmp_path: Path,
) -> None:
    manifest, campaign = _campaign(tmp_path)
    report = evaluate_campaign(manifest, campaign)

    assert report.decision == "PASS"
    assert {result.policy_id for result in report.results}.issuperset(
        {
            "campaign.provenance",
            "campaign.claim_evidence",
            "campaign.single_message",
            "campaign.thumbnail_readability",
            "campaign.ocr_text_agreement",
            "campaign.duplicate_composition",
        }
    )
    assert all(result.passed for result in report.results)
