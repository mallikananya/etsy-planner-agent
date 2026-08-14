from __future__ import annotations

import hashlib
from typing import List, Sequence

from planner_generator.mockups.models import MockupArtifact

from .models import CampaignPlan, SlideBrief, VerifiedClaim, VerifiedProductManifest


def plan_campaign(
    manifest: VerifiedProductManifest,
    mockups: Sequence[MockupArtifact],
    *,
    attempt: int = 1,
) -> CampaignPlan:
    available = {item.mockup_type: item for item in mockups}
    if not available:
        raise ValueError("Campaign planning requires verified mockups.")
    claims = {item.supported_capability: item for item in manifest.claims}
    fallback_claim = manifest.claims[0]
    hero_claim = claims.get("internal_navigation", claims.get("multi_format", fallback_claim))
    definitions = [
        (
            "hero",
            "Is this made for my planning needs?",
            manifest.product_name,
            hero_claim,
            _proof_mockup(mockups, hero_claim, "tablet_hero"),
            "Make the product identity and real page proof immediately clear.",
            "hero-focused" if attempt == 1 else "hero-proof-forward",
        ),
        (
            "product_system_overview",
            "What pages are included?",
            _claim(claims, "two_page_fixture", fallback_claim).text,
            _claim(claims, "two_page_fixture", fallback_claim),
            _mockup(available, "page_cascade"),
            "Show breadth with traceable customer pages.",
            "overview-cascade",
        ),
    ]
    if "internal_navigation" in manifest.capabilities:
        navigation = _claim(claims, "internal_navigation", fallback_claim)
        definitions.append(
            (
                "feature_proof",
                "How does the tablet edition help me move around?",
                navigation.text,
                navigation,
                _proof_mockup(mockups, navigation, "tablet_hero"),
                "Prove a verified functional feature with an actual page.",
                "feature-detail",
            )
        )
    if "multi_format" in manifest.capabilities:
        multi_format = _claim(claims, "multi_format", fallback_claim)
        definitions.append(
            (
                "compatibility",
                "Can I use it in more than one format?",
                multi_format.text,
                multi_format,
                _proof_mockup(mockups, multi_format, "digital_print_comparison"),
                "Resolve format compatibility with side-by-side proof.",
                "format-comparison",
            )
        )
    definitions.append(
        (
            "included_files",
            "What exactly will I receive?",
            _claim(claims, "two_page_fixture", fallback_claim).text,
            _claim(claims, "two_page_fixture", fallback_claim),
            _mockup(available, "printable_stack", "page_cascade"),
            "Close with a concise, evidence-backed inclusion summary.",
            "included-files",
        )
    )
    slides: List[SlideBrief] = []
    for order, definition in enumerate(definitions, start=1):
        slide_type, question, message, claim, mockup, purpose, template = definition
        slides.append(
            SlideBrief(
                order=order,
                slide_type=slide_type,
                buyer_question=question,
                primary_message=message,
                verified_claim_id=claim.claim_id,
                visible_proof_artifact_id=mockup.artifact_id,
                emotional_or_functional_purpose=purpose,
                selected_mockup_id=mockup.artifact_id,
                composition_template=template,
                copy_limit=80,
                thumbnail_safe_region=(0.05, 0.06, 0.9, 0.84),
            )
        )
    digest = hashlib.sha256(
        (
            manifest.spec_sha256
            + "|"
            + str(attempt)
            + "|"
            + "|".join(item.output_sha256 for item in mockups)
            + "|"
            + "|".join(item.verified_claim_id for item in slides)
        ).encode("utf-8")
    ).hexdigest()[:20]
    return CampaignPlan(
        campaign_id=f"campaign-{digest}",
        product_id=manifest.product_id,
        product_name=manifest.product_name,
        mockups=tuple(mockups),
        slides=tuple(slides),
        palette=("#f4f1eb", "#fffdf8", "#25324a", "#59657a", "#e8edf3"),
        quality_standard_id="atelier_aurelia.v1",
    )


def _claim(
    claims: dict[str, VerifiedClaim],
    capability: str,
    fallback: VerifiedClaim,
) -> VerifiedClaim:
    return claims.get(capability, fallback)


def _mockup(
    mockups: dict[str, MockupArtifact],
    requested: str,
    fallback: str | None = None,
) -> MockupArtifact:
    result = mockups.get(requested)
    if result is None and fallback is not None:
        result = mockups.get(fallback)
    if result is None:
        result = next(iter(mockups.values()))
    return result


def _proof_mockup(
    mockups: Sequence[MockupArtifact],
    claim: VerifiedClaim,
    preferred_type: str,
) -> MockupArtifact:
    supporting = tuple(
        item
        for item in mockups
        if claim.evidence.artifact_id in item.canonical_source_artifact_ids
    )
    if not supporting:
        raise ValueError(
            f"No mockup visibly proves verified claim '{claim.claim_id}'."
        )
    return next(
        (item for item in supporting if item.mockup_type == preferred_type),
        supporting[0],
    )
