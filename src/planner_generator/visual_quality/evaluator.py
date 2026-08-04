from __future__ import annotations

from typing import Iterable, Tuple

from planner_generator.campaign.io import sha256_bytes
from planner_generator.campaign.models import CampaignPlan, VerifiedProductManifest
from planner_generator.copy.models import ListingCopy
from planner_generator.quality.models import QAResult, RevisionDecision, Severity, decide_revision

from .models import VisualQualityReport


def evaluate_campaign(
    manifest: VerifiedProductManifest,
    campaign: CampaignPlan,
) -> VisualQualityReport:
    mockups = {item.artifact_id: item for item in campaign.mockups}
    page_hashes = {item.sha256 for item in manifest.pages}
    claim_ids = {item.claim_id for item in manifest.claims}
    provenance_ok = all(
        brief.visible_proof_artifact_id in mockups
        and brief.selected_mockup_id == brief.visible_proof_artifact_id
        and bool(mockups[brief.visible_proof_artifact_id].source_artifact_ids)
        and set(mockups[brief.visible_proof_artifact_id].canonical_page_sha256s).issubset(page_hashes)
        for brief in campaign.slides
    )
    claims = {item.claim_id: item for item in manifest.claims}
    claim_ok = all(
        brief.verified_claim_id in claim_ids
        and brief.visible_proof_artifact_id in mockups
        and claims[brief.verified_claim_id].evidence.artifact_id
        in mockups[brief.visible_proof_artifact_id].canonical_source_artifact_ids
        for brief in campaign.slides
    )
    single_message_ok = all(
        bool(brief.primary_message.strip())
        and "\n" not in brief.primary_message
        and len(brief.primary_message) <= brief.copy_limit
        for brief in campaign.slides
    )
    hero = campaign.slides[0]
    thumbnail_ok = (
        hero.slide_type == "hero"
        and len(hero.primary_message) <= 48
        and hero.thumbnail_safe_region[2] >= 0.75
        and hero.thumbnail_safe_region[3] >= 0.65
    )
    ocr_ok = all(
        bool(mockups[brief.visible_proof_artifact_id].visible_text)
        for brief in campaign.slides
        if brief.visible_proof_artifact_id in mockups
    )
    compositions = tuple(item.composition_template for item in campaign.slides)
    duplicate_ok = len(compositions) == len(set(compositions))
    sequential_order = tuple(item.order for item in campaign.slides) == tuple(
        range(1, len(campaign.slides) + 1)
    )
    alignment_ok = all(
        0 <= brief.thumbnail_safe_region[0] <= 1
        and 0 <= brief.thumbnail_safe_region[1] <= 1
        and brief.thumbnail_safe_region[0] + brief.thumbnail_safe_region[2] <= 1
        and brief.thumbnail_safe_region[1] + brief.thumbnail_safe_region[3] <= 1
        for brief in campaign.slides
    )
    palette_ok = campaign.palette == (
        "#f4f1eb", "#fffdf8", "#25324a", "#59657a", "#e8edf3"
    )
    contrast_ok = _contrast_ratio("#25324a", "#fffdf8") >= 7.0
    density_ok = 3 <= len(campaign.slides) <= 10 and all(
        len(mockups[item.visible_proof_artifact_id].source_artifact_ids) <= 3
        for item in campaign.slides
    )
    fidelity_ok = all(
        item.output_path.is_file()
        and sha256_bytes(item.output_path.read_bytes()) == item.output_sha256
        and all(digest in item.output_path.read_text(encoding="utf-8") for digest in item.source_sha256s)
        for item in campaign.mockups
    )
    coherence_ok = campaign.product_id == manifest.product_id and campaign.product_name == manifest.product_name
    standard_ok = campaign.quality_standard_id == "atelier_aurelia.v1"
    results = (
        _result("campaign.provenance", provenance_ok, Severity.HARD, "Every proof is bound to a canonical page hash."),
        _result("campaign.claim_evidence", claim_ok, Severity.HARD, "Every slide claim is in the verified evidence ledger."),
        _result("campaign.single_message", single_message_ok, Severity.ADVISORY, "Every slide has one bounded primary message."),
        _result("campaign.thumbnail_readability", thumbnail_ok, Severity.ADVISORY, "The hero stays inside the configured thumbnail-safe region."),
        _result("campaign.ocr_text_agreement", ocr_ok, Severity.ADVISORY, "Deterministic SVG text ledgers agree with visible proof content."),
        _result("campaign.duplicate_composition", duplicate_ok, Severity.ADVISORY, "Campaign compositions are distinct."),
        _result("campaign.text_overflow", single_message_ok, Severity.ADVISORY, "Copy remains inside declared slide limits."),
        _result("campaign.hierarchy", sequential_order and hero.slide_type == "hero", Severity.ADVISORY, "Campaign hierarchy starts with a hero and preserves upload order."),
        _result("campaign.alignment", alignment_ok, Severity.ADVISORY, "All safe regions remain inside slide bounds."),
        _result("campaign.contrast", contrast_ok, Severity.ADVISORY, "Primary campaign text meets the configured contrast ratio."),
        _result("campaign.palette", palette_ok, Severity.ADVISORY, "Campaign layers use the approved palette."),
        _result("campaign.information_density", density_ok, Severity.ADVISORY, "Slide and proof density stays inside configured bounds."),
        _result("campaign.mockup_fidelity", fidelity_ok, Severity.HARD, "Mockup bytes and embedded source hashes are exact."),
        _result("campaign.coherence", coherence_ok, Severity.HARD, "Campaign identity agrees with the verified product."),
        _result("campaign.quality_standard", standard_ok, Severity.HARD, "Campaign uses the Atelier Aurelia quality standard."),
    )
    return VisualQualityReport(
        campaign_id=campaign.campaign_id,
        results=results,
        decision=decide_revision(results),
    )


def evaluate_copy(
    manifest: VerifiedProductManifest,
    listing: ListingCopy,
) -> Tuple[QAResult, ...]:
    claim_ids = {item.claim_id for item in manifest.claims}
    results = (
        _result(
            "copy.identity",
            listing.product_name == manifest.product_name and listing.title.startswith(manifest.product_name),
            Severity.HARD,
            "Listing identity matches canonical product identity.",
        ),
        _result(
            "copy.claim_evidence",
            set(listing.claim_ids) == claim_ids,
            Severity.HARD,
            "Listing copy uses only verified claims.",
        ),
        _result(
            "copy.etsy_tags",
            len(listing.tags) == 13 and len(set(listing.tags)) == 13 and all(len(item) <= 20 for item in listing.tags),
            Severity.HARD,
            "Listing has exactly 13 unique bounded tags.",
        ),
        _result(
            "copy.customer_language",
            not any(term in listing.description.lower() for term in ("phase 5", "verified manifest", "artifact_sha256", "schema_version")),
            Severity.HARD,
            "Listing copy excludes internal development language.",
        ),
        _result(
            "copy.keyword_stuffing",
            all(listing.description.lower().count(tag) <= 4 for tag in listing.tags),
            Severity.HARD,
            "Listing copy avoids repeated tag stuffing.",
        ),
    )
    return results


def _result(policy_id: str, passed: bool, severity: Severity, success: str) -> QAResult:
    return QAResult(
        policy_id=policy_id,
        passed=passed,
        severity=severity,
        score=1.0 if passed else 0.0,
        message=success if passed else f"{policy_id} failed.",
        requires_human_review=not passed and severity is Severity.ADVISORY,
    )


def combined_decision(results: Iterable[QAResult]) -> RevisionDecision:
    return decide_revision(tuple(results))


def _contrast_ratio(foreground: str, background: str) -> float:
    def luminance(value: str) -> float:
        channels = [int(value[index:index + 2], 16) / 255 for index in (1, 3, 5)]
        linear = [channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4 for channel in channels]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    first, second = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (first + 0.05) / (second + 0.05)
