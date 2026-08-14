from __future__ import annotations

import html
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Tuple

from planner_generator.artifacts.paths import ProductRunPaths
from planner_generator.assets.models import UsageScope
from planner_generator.assets.registry import load_asset_registry
from planner_generator.campaign.io import atomic_write, sha256_bytes
from planner_generator.copy.engine import generate_listing_copy
from planner_generator.demonstrations.renderer import render_demonstrations
from planner_generator.mockups.composer import compose_mockups
from planner_generator.quality.models import RevisionDecision, decide_revision
from planner_generator.revision.engine import run_bounded_revision
from planner_generator.visual_quality.evaluator import evaluate_campaign, evaluate_copy

from .loader import load_verified_product
from .models import CampaignPlan, MarketingAttempt
from .planner import plan_campaign
from .renderer import (
    RenderedSlide,
    render_campaign,
    render_contact_sheet,
    render_mockup_contact_sheet,
)


@dataclass(frozen=True)
class ListingPackageResult:
    decision: str
    run_root: Path
    package_manifest_path: Path
    showroom_path: Path
    mockup_contact_sheet_path: Path
    carousel_contact_sheet_path: Path
    gallery_simulation_path: Path
    mobile_thumbnail_path: Path


def build_listing_package(
    *,
    manifest_path: str | Path,
    output_root: str | Path,
    run_id: str,
    asset_registry_path: str | Path | None = None,
    asset_root: str | Path | None = None,
    retry_budget: int = 2,
) -> ListingPackageResult:
    input_path = Path(manifest_path)
    loaded = load_verified_product(input_path)
    manifest = loaded.manifest
    licensed_assets = _license_report(
        manifest.marketing_asset_ids,
        asset_registry_path=asset_registry_path,
        asset_root=asset_root,
    )
    paths = ProductRunPaths(output_root, manifest.product_id, manifest.revision, run_id)
    marketing_root = paths.prepare_destination("marketing/.root").parent
    demonstrations = render_demonstrations(
        manifest,
        input_root=input_path.parent,
        output_root=marketing_root / "demonstrations",
    )
    mockups = compose_mockups(
        manifest,
        demonstrations=demonstrations,
        input_root=input_path.parent,
        output_root=marketing_root / "mockups",
    )
    listing = generate_listing_copy(manifest)
    plans: Dict[int, CampaignPlan] = {}

    def build(attempt: int) -> MarketingAttempt:
        plan = plan_campaign(manifest, mockups, attempt=attempt)
        plans[attempt] = plan
        return MarketingAttempt(attempt=attempt, campaign_id=plan.campaign_id)

    def evaluate(candidate: MarketingAttempt):
        report = evaluate_campaign(manifest, plans[candidate.attempt])
        return (*report.results, *evaluate_copy(manifest, listing))

    revision = run_bounded_revision(
        build=build,
        evaluate=evaluate,
        retry_budget=retry_budget,
    )
    reports_root = marketing_root / "reports"
    _write_json(reports_root / "revision-report.json", revision.to_dict())
    if revision.decision is not RevisionDecision.PASS or revision.selected_attempt is None:
        raise ValueError(
            f"Listing package did not pass automated revision: {revision.decision.value}."
        )
    campaign = plans[revision.selected_attempt]
    visual_report = evaluate_campaign(manifest, campaign)
    copy_results = evaluate_copy(manifest, listing)
    if decide_revision((*visual_report.results, *copy_results)) is not RevisionDecision.PASS:
        raise ValueError("Final listing package failed its immutable QA gate.")
    slides = render_campaign(campaign, output_root=marketing_root / "carousel")
    review_root = marketing_root / "review"
    mockup_sheet = render_mockup_contact_sheet(
        mockups, destination=review_root / "mockup-contact-sheet.svg"
    )
    carousel_sheet = render_contact_sheet(
        slides,
        destination=review_root / "carousel-contact-sheet.svg",
        title="Etsy Carousel",
    )
    gallery = render_contact_sheet(
        slides,
        destination=review_root / "etsy-gallery-simulation.svg",
        title="Etsy Gallery Simulation",
    )
    mobile = render_contact_sheet(
        slides,
        destination=review_root / "mobile-thumbnail-simulation.svg",
        title="Mobile Thumbnail Simulation",
        thumbnail=True,
    )
    copy_report = {
        "schema_version": "1.0",
        "decision": decide_revision(copy_results).value,
        "results": [item.to_dict() for item in copy_results],
    }
    claim_report = {
        "schema_version": "1.0",
        "spec_sha256": manifest.spec_sha256,
        "claims": [item.to_dict() for item in manifest.claims],
        "decision": "PASS",
    }
    asset_report = {
        "schema_version": "1.0",
        "decision": "PASS",
        "assets": licensed_assets,
        "attribution_notices": [
            item["attribution_text"] for item in licensed_assets if item["attribution_required"]
        ],
    }
    etsy_report = {
        "schema_version": "1.0",
        "decision": "PASS",
        "title_characters": len(listing.title),
        "tag_count": len(listing.tags),
        "digital_only": True,
        "publication_performed": False,
    }
    listing_path = _write_json(marketing_root / "listing-metadata.json", listing.to_dict())
    visual_path = _write_json(reports_root / "visual-qa-report.json", visual_report.to_dict())
    copy_path = _write_json(reports_root / "copy-qa-report.json", copy_report)
    claim_path = _write_json(reports_root / "claim-evidence-report.json", claim_report)
    asset_path = _write_json(reports_root / "asset-license-report.json", asset_report)
    etsy_path = _write_json(reports_root / "etsy-qa-report.json", etsy_report)
    campaign_path = _write_json(marketing_root / "campaign-plan.json", _relative_payload(campaign.to_dict(), marketing_root))
    showroom = _write_showroom(marketing_root, manifest.product_name, slides, listing)
    package_payload = {
        "schema_version": "1.0",
        "package_kind": "verified_listing_package",
        "product_id": manifest.product_id,
        "product_name": manifest.product_name,
        "revision": manifest.revision,
        "run_id": run_id,
        "input_bindings": {
            "spec_sha256": manifest.spec_sha256,
            "artifact_manifest_sha256": manifest.artifact_manifest_sha256,
            "quality_report_sha256": manifest.quality_report_sha256,
            "verified_manifest_sha256": loaded.source_sha256,
        },
        "listing": listing.to_dict(),
        "campaign_id": campaign.campaign_id,
        "demonstrations": [_relative_payload(item.to_dict(), marketing_root) for item in demonstrations],
        "mockups": [_relative_payload(item.to_dict(), marketing_root) for item in mockups],
        "carousel": [_relative_payload(item.to_dict(), marketing_root) for item in slides],
        "thumbnail_recommendation": slides[0].artifact_id,
        "reports": {
            "claim_evidence": _relative(claim_path, marketing_root),
            "copy_qa": _relative(copy_path, marketing_root),
            "visual_qa": _relative(visual_path, marketing_root),
            "asset_license": _relative(asset_path, marketing_root),
            "etsy_qa": _relative(etsy_path, marketing_root),
        },
        "review": {
            "mockup_contact_sheet": _relative(mockup_sheet, marketing_root),
            "carousel_contact_sheet": _relative(carousel_sheet, marketing_root),
            "gallery_simulation": _relative(gallery, marketing_root),
            "mobile_thumbnail_simulation": _relative(mobile, marketing_root),
            "showroom": _relative(showroom, marketing_root),
        },
        "artifacts": {
            "listing_metadata": _relative(listing_path, marketing_root),
            "campaign_plan": _relative(campaign_path, marketing_root),
        },
        "verification": {
            "decision": "PASS",
            "selected_attempt": revision.selected_attempt,
            "retry_budget": revision.retry_budget,
            "publication_performed": False,
        },
    }
    if input_path.is_symlink() or sha256_bytes(input_path.read_bytes()) != loaded.source_sha256:
        raise ValueError("Verified product manifest changed during the marketing run.")
    package_manifest = _write_json(
        marketing_root / "listing-package-manifest.json", package_payload
    )
    return ListingPackageResult(
        decision="PASS",
        run_root=paths.run_root,
        package_manifest_path=package_manifest,
        showroom_path=showroom,
        mockup_contact_sheet_path=mockup_sheet,
        carousel_contact_sheet_path=carousel_sheet,
        gallery_simulation_path=gallery,
        mobile_thumbnail_path=mobile,
    )


def _license_report(
    asset_ids: Tuple[str, ...],
    *,
    asset_registry_path: str | Path | None,
    asset_root: str | Path | None,
) -> list[Dict[str, Any]]:
    if not asset_ids:
        return []
    if asset_registry_path is None or asset_root is None:
        raise ValueError("Marketing assets require an asset registry and asset root.")
    registry = load_asset_registry(asset_registry_path)
    records = []
    for asset_id in asset_ids:
        record, _content = registry.require_approved_bytes(
            asset_id, UsageScope.MARKETING_ONLY, asset_root=asset_root
        )
        evidence = record.license_evidence
        if evidence is None:
            raise ValueError(f"Marketing asset '{asset_id}' has no license evidence.")
        records.append(
            {
                "asset_id": record.asset_id,
                "content_sha256": record.content_sha256,
                "license_id": record.license_id,
                "license_evidence_sha256": evidence.evidence_sha256,
                "attribution_required": evidence.attribution_required,
                "attribution_text": evidence.attribution_text,
                "usage_scope": UsageScope.MARKETING_ONLY.value,
            }
        )
    return records


def _write_showroom(marketing_root: Path, product_name: str, slides: Tuple[RenderedSlide, ...], listing: Any) -> Path:
    cards = "".join(
        f'<figure><img src="{html.escape(_relative(item.output_path, marketing_root))}" alt="{html.escape(item.slide_type)}"><figcaption>{item.order:02d} · {html.escape(item.slide_type.replace("_", " ").title())}</figcaption></figure>'
        for item in slides
    )
    document = (
        '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Listing showroom</title><style>body{font-family:system-ui,sans-serif;margin:0;background:#f4f1eb;color:#25324a}'
        'main{max-width:1200px;margin:auto;padding:48px}h1{font-size:42px}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px}'
        'figure{margin:0;background:white;padding:16px;border-radius:20px}img{width:100%;display:block}figcaption{padding:12px 4px 2px}'
        '.copy{white-space:pre-wrap;background:white;padding:24px;border-radius:20px;margin-top:32px}@media(max-width:760px){.grid{grid-template-columns:1fr}}</style></head><body><main>'
        f'<p>Atelier Aurelia · Local review only</p><h1>{html.escape(product_name)}</h1><div class="grid">{cards}</div>'
        f'<section class="copy"><h2>Listing copy</h2>{html.escape(listing.description)}</section>'
        '</main></body></html>'
    ).encode("utf-8")
    return atomic_write(marketing_root / "review" / "showroom.html", document)


def _write_json(path: Path, payload: Any) -> Path:
    content = (json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
    return atomic_write(path, content)


def _relative(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _relative_payload(payload: Any, root: Path) -> Any:
    if isinstance(payload, dict):
        return {key: _relative_payload(value, root) for key, value in payload.items()}
    if isinstance(payload, list):
        return [_relative_payload(value, root) for value in payload]
    if isinstance(payload, str):
        try:
            path = Path(payload)
            if path.is_absolute():
                return path.relative_to(root).as_posix()
        except ValueError:
            return payload
    return payload
