from __future__ import annotations

import binascii
import hashlib
import struct
import zlib
from pathlib import Path
from typing import Any, Dict, Tuple
from zipfile import ZIP_DEFLATED, ZipFile


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _png(width: int, height: int, rgb: Tuple[int, int, int]) -> bytes:
    def chunk(kind: bytes, payload: bytes) -> bytes:
        body = kind + payload
        return struct.pack(">I", len(payload)) + body + struct.pack(">I", binascii.crc32(body) & 0xFFFFFFFF)

    scanline = bytes((0,)) + bytes(rgb) * width
    pixels = scanline * height
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(pixels))
        + chunk(b"IEND", b"")
    )


def release_fixture(
    artifact_root: Path,
    *,
    unsafe_zip_member: str | None = None,
) -> Tuple[Dict[str, Any], Dict[str, Path]]:
    customer_dir = artifact_root / "customer-files"
    campaign_dir = artifact_root / "campaign"
    customer_dir.mkdir(parents=True)
    campaign_dir.mkdir(parents=True)

    bundle = customer_dir / "academic-student-planner.zip"
    with ZipFile(bundle, "w", ZIP_DEFLATED) as archive:
        archive.writestr("Academic Student Planner.pdf", b"%PDF-1.4\n% fixture customer file\n%%EOF\n")
        archive.writestr("README.txt", b"Open the PDF in a compatible PDF reader.\n")
        if unsafe_zip_member is not None:
            archive.writestr(unsafe_zip_member, b"must never escape the customer package")

    instructions = customer_dir / "download-instructions.pdf"
    instructions.write_bytes(b"%PDF-1.4\n% fixture instructions\n%%EOF\n")

    hero = campaign_dir / "01-hero.png"
    hero.write_bytes(_png(3, 2, (82, 94, 122)))
    overview = campaign_dir / "02-overview.png"
    overview.write_bytes(_png(3, 2, (209, 188, 151)))

    release = {
        "schema_version": "1.0",
        "release_id": "release-academic-student-r1",
        "product_id": "academic-student-planner",
        "product_revision": 1,
        "run_id": "run-academic-student-r1",
        "specification_hash": "a" * 64,
        "release_status": "verified",
        "customer_files": [
            {
                "artifact_id": "customer-zip",
                "path": "customer-files/academic-student-planner.zip",
                "content_hash": sha256_bytes(bundle.read_bytes()),
                "file_size": bundle.stat().st_size,
                "upload_name": "Academic Student Planner.zip",
                "upload_order": 1,
            }
        ],
        "listing_images": [
            {
                "artifact_id": "hero-image",
                "path": "campaign/01-hero.png",
                "content_hash": sha256_bytes(hero.read_bytes()),
                "width": 3,
                "height": 2,
                "upload_order": 1,
                "role": "hero",
            },
            {
                "artifact_id": "overview-image",
                "path": "campaign/02-overview.png",
                "content_hash": sha256_bytes(overview.read_bytes()),
                "width": 3,
                "height": 2,
                "upload_order": 2,
                "role": "product_overview",
            },
        ],
        "listing": {
            "title": "Academic Student Planner for Focused Weekly Planning",
            "description": "A verified digital planner with printable and tablet-ready pages.",
            "tags": [
                "student planner",
                "academic planner",
                "weekly planner",
                "digital planner",
                "printable planner",
                "college planner",
                "school organizer",
                "assignment tracker",
                "study planner",
                "semester planner",
                "class schedule",
                "deadline tracker",
                "student download",
            ],
            "category": "digital_planners",
            "attributes": {"occasion": "back_to_school", "orientation": "portrait"},
            "price_recommendation": "12.00",
            "quantity": 999,
            "digital_product": True,
        },
        "instructions": {
            "artifact_id": "download-instructions",
            "path": "customer-files/download-instructions.pdf",
            "content_hash": sha256_bytes(instructions.read_bytes()),
            "file_size": instructions.stat().st_size,
        },
        "claims": {"claim_evidence_ledger_id": "claim-ledger-academic-r1"},
        "quality": {
            "product_qa_report_id": "product-qa-academic-r1",
            "visual_qa_report_id": "visual-qa-academic-r1",
            "copy_qa_report_id": "copy-qa-academic-r1",
            "asset_qa_report_id": "asset-qa-academic-r1",
            "etsy_preflight_report_id": "etsy-preflight-academic-r1",
        },
        "approval": {"required_action": "final_etsy_draft_approval"},
        "assets": {"license_report_id": "license-report-academic-r1"},
        "revision_history": [],
    }
    return release, {
        "bundle": bundle,
        "instructions": instructions,
        "hero": hero,
        "overview": overview,
    }
