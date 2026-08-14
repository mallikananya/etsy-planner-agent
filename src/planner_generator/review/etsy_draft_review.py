"""A compact internal page for evidence Etsy's draft UI does not expose."""

from __future__ import annotations

import html
from pathlib import Path

from planner_generator.campaign.io import atomic_write
from planner_generator.publishing.etsy.submission import EtsyDraftReceipt
from planner_generator.release.models import ReleaseCandidate


def write_etsy_draft_review(
    candidate: ReleaseCandidate,
    receipt: EtsyDraftReceipt,
    path: str | Path,
) -> Path:
    if receipt.release_id != candidate.release_id or receipt.release_sha256 != candidate.release_sha256:
        raise ValueError("Draft receipt is not bound to the selected release candidate.")
    quality_ids = (
        candidate.quality.product_qa_report_id,
        candidate.quality.visual_qa_report_id,
        candidate.quality.copy_qa_report_id,
        candidate.quality.asset_qa_report_id,
        candidate.quality.etsy_preflight_report_id,
    )
    rows = (
        ("Release", candidate.release_id),
        ("Release SHA-256", candidate.release_sha256),
        ("Product", candidate.product_id),
        ("Revision", str(candidate.product_revision)),
        ("Etsy listing ID", str(receipt.listing_id)),
        ("Remote verification", receipt.verification_status),
        ("Remote state SHA-256", receipt.verified_remote_state_sha256),
        ("Customer files", str(len(candidate.customer_files))),
        ("Listing images", str(len(candidate.listing_images))),
        ("Claim evidence ledger", candidate.claims.claim_evidence_ledger_id),
        ("Asset license report", candidate.assets.license_report_id),
        ("Quality reports", ", ".join(quality_ids)),
        ("Revision history entries", str(len(candidate.revision_history))),
    )
    table = "\n".join(
        "<tr><th>{}</th><td>{}</td></tr>".format(html.escape(label), html.escape(value))
        for label, value in rows
    )
    document = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Etsy Draft Review — {release}</title>
<style>body{{font:16px system-ui;max-width:960px;margin:3rem auto;padding:0 1rem;color:#252525}}table{{border-collapse:collapse;width:100%}}th,td{{padding:.7rem;border-bottom:1px solid #ddd;text-align:left;vertical-align:top}}th{{width:15rem}}.status{{padding:.8rem;background:#eff8ef;border-left:4px solid #287a37}}</style></head>
<body><h1>Final Etsy draft review</h1><p class="status">The remote draft matched the immutable local release. Live publication still requires explicit current approval.</p>
<table>{table}</table></body></html>
""".format(release=html.escape(candidate.release_id), table=table)
    return atomic_write(path, document.encode("utf-8"))
