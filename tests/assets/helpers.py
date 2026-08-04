from __future__ import annotations

import base64
import hashlib

from planner_generator.assets.models import (
    AssetDecision,
    AssetRecord,
    AssetSourceType,
    CodeAssetProvenance,
    LicenseEvidence,
    UsageScope,
    VisualPurpose,
)


CONTENT = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)
CONTENT_SHA256 = hashlib.sha256(CONTENT).hexdigest()


def approved_code_record(**changes) -> AssetRecord:
    values = {
        "schema_version": "1.0",
        "asset_id": "code-ornament",
        "source_type": AssetSourceType.CODE_GENERATED,
        "source_url": "generated://code/planner_generator.assets.fixtures",
        "creator": "Atelier Aurelia code generator",
        "license_id": "generated",
        "license_evidence": LicenseEvidence(
            evidence_url="generated://evidence/code-ornament",
            evidence_sha256="b" * 64,
            retrieved_on="2026-08-03",
            source_verified=True,
            commercial_use=True,
            modification_allowed=True,
            redistribution_allowed=True,
            attribution_required=False,
            attribution_text="",
            attribution_can_be_satisfied=True,
            etsy_compatible=True,
        ),
        "retrieved_on": "2026-08-03",
        "content_sha256": CONTENT_SHA256,
        "media_type": "image/png",
        "size_bytes": len(CONTENT),
        "relative_path": "approved/code-ornament.png",
        "permitted_scopes": (
            UsageScope.CUSTOMER_FILE_REDISTRIBUTED,
            UsageScope.PRODUCT_EMBEDDED,
            UsageScope.MARKETING_ONLY,
        ),
        "products_using": (),
        "visual_purpose": VisualPurpose.ORNAMENT,
        "cost_cents": 0,
        "contains_protected_branding": False,
        "copied_reference_content": False,
        "technical_quality_passed": True,
        "decision": AssetDecision.APPROVED,
        "decision_reasons": ("All evidence and intended scopes are verified.",),
        "ai_provenance": None,
        "code_provenance": CodeAssetProvenance(
            generator_id="fixture-generator",
            generator_version="1.0",
            generated_on="2026-08-03",
            output_sha256=CONTENT_SHA256,
        ),
    }
    values.update(changes)
    return AssetRecord(**values)
