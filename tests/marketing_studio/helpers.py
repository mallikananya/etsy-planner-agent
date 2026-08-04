from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


FIXTURE_ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "marketing_studio"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verified_manifest_dict(**changes: Any) -> dict[str, Any]:
    weekly = FIXTURE_ROOT / "page-01-weekly.svg"
    assignments = FIXTURE_ROOT / "page-02-assignments.svg"
    pages = [
        {
            "artifact_id": "page-weekly-letter",
            "page_id": "weekly-schedule",
            "page_number": 1,
            "page_role": "weekly_schedule",
            "template_id": "weekly_academic_schedule.v1",
            "format_id": "us_letter_print.v1",
            "media_type": "image/svg+xml",
            "relative_path": "page-01-weekly.svg",
            "sha256": sha256_file(weekly),
            "width": 800,
            "height": 1000,
            "section_ids": ["schedule", "priorities", "notes"],
            "visible_text": [
                "Academic Focus Planner",
                "Weekly Schedule",
                "Schedule",
                "Priorities",
                "Notes",
            ],
        },
        {
            "artifact_id": "page-assignments-tablet",
            "page_id": "assignment-tracker",
            "page_number": 2,
            "page_role": "assignment_tracker",
            "template_id": "assignment_tracker_editorial.v1",
            "format_id": "tablet_4_3.v1",
            "media_type": "image/svg+xml",
            "relative_path": "page-02-assignments.svg",
            "sha256": sha256_file(assignments),
            "width": 800,
            "height": 1000,
            "section_ids": ["assignments"],
            "visible_text": [
                "Academic Focus Planner",
                "Assignment Tracker",
                "Assignments",
            ],
        },
    ]
    claims = [
        {
            "claim_id": "claim-two-pages",
            "text": "Includes two planner pages",
            "supported_capability": "two_page_fixture",
            "evidence": {
                "schema_version": "1.0",
                "claim_id": "claim-two-pages",
                "supported_capability": "two_page_fixture",
                "product_revision": "r1",
                "spec_sha256": "a" * 64,
                "artifact_id": pages[0]["artifact_id"],
                "artifact_sha256": pages[0]["sha256"],
                "evidence_kind": "page_inventory",
                "page_numbers": [1, 2],
            },
        },
        {
            "claim_id": "claim-multiformat",
            "text": "Includes print and tablet formats",
            "supported_capability": "multi_format",
            "evidence": {
                "schema_version": "1.0",
                "claim_id": "claim-multiformat",
                "supported_capability": "multi_format",
                "product_revision": "r1",
                "spec_sha256": "a" * 64,
                "artifact_id": pages[1]["artifact_id"],
                "artifact_sha256": pages[1]["sha256"],
                "evidence_kind": "format_manifest",
                "page_numbers": [2],
            },
        },
        {
            "claim_id": "claim-navigation",
            "text": "Includes linked tablet navigation",
            "supported_capability": "internal_navigation",
            "evidence": {
                "schema_version": "1.0",
                "claim_id": "claim-navigation",
                "supported_capability": "internal_navigation",
                "product_revision": "r1",
                "spec_sha256": "a" * 64,
                "artifact_id": pages[1]["artifact_id"],
                "artifact_sha256": pages[1]["sha256"],
                "evidence_kind": "pdf_link_annotation",
                "page_numbers": [2],
            },
        },
    ]
    payload: dict[str, Any] = {
        "schema_version": "1.0",
        "manifest_kind": "verified_product_fixture",
        "verification_decision": "PASS",
        "product_id": "academic-focus-fixture",
        "product_name": "Academic Focus Planner",
        "brand_name": "Atelier Aurelia",
        "revision": "r1",
        "run_id": "phase5-input",
        "spec_sha256": "a" * 64,
        "artifact_manifest_sha256": "b" * 64,
        "quality_report_sha256": "c" * 64,
        "capabilities": ["two_page_fixture", "multi_format", "internal_navigation"],
        "formats": ["us_letter_print.v1", "tablet_4_3.v1"],
        "pages": pages,
        "claims": claims,
        "marketing_asset_ids": [],
        "buyer": {
            "audience": "students balancing classes and deadlines",
            "primary_outcome": "see weekly work and assignments clearly",
            "niche_terms": ["student planner", "assignment tracker", "weekly schedule"],
        },
        "demonstrations": [
            {
                "demonstration_id": "weekly-filled-example",
                "source_page_id": "weekly-schedule",
                "sample_content": {
                    "schedule": ["09:00 Biology", "13:00 Study block"],
                    "priorities": ["Submit essay"],
                },
            }
        ],
    }
    payload.update(changes)
    return payload


def write_verified_fixture(root: Path, **changes: Any) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for source in FIXTURE_ROOT.glob("*.svg"):
        (root / source.name).write_bytes(source.read_bytes())
    path = root / "verified-product-manifest.json"
    path.write_text(
        json.dumps(verified_manifest_dict(**changes), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return path
