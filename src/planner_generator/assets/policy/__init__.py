from __future__ import annotations

import hashlib
import ipaddress
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlsplit

from planner_generator.assets.licensing import MAX_ASSET_BYTES, validate_png_bytes
from planner_generator.assets.models import (
    AssetDecision,
    AssetPolicyResult,
    AssetRecord,
    AssetSourceType,
    UsageScope,
    VisualPurpose,
)


APPROVED_LICENSES = frozenset(
    {
        "Apache-2.0",
        "BSD-2-Clause",
        "BSD-3-Clause",
        "CC-BY-4.0",
        "CC0-1.0",
        "MIT",
        "OFL-1.1",
        "generated",
        "owned",
        "proprietary",
    }
)


class AssetGateError(RuntimeError):
    """Raised before rendering when an asset lacks scoped approval."""


def evaluate_asset(
    record: AssetRecord,
    intended_scope: UsageScope,
    *,
    file_path: Optional[Path] = None,
) -> AssetPolicyResult:
    """Evaluate one immutable record with deterministic, reject-by-default rules."""

    if not isinstance(record, AssetRecord):
        raise TypeError("record must be an AssetRecord.")
    scope = UsageScope(intended_scope)
    rejected = _rejection_reasons(record, scope)
    if rejected:
        return AssetPolicyResult(AssetDecision.REJECTED, tuple(rejected))

    quarantined = _quarantine_reasons(record, file_path)
    if quarantined:
        return AssetPolicyResult(AssetDecision.QUARANTINED, tuple(quarantined))

    if record.technical_quality_passed is None:
        return AssetPolicyResult(
            AssetDecision.NEEDS_REVIEW,
            ("Technical and visual quality review is incomplete.",),
        )
    if (
        record.source_type is AssetSourceType.AI_GENERATED
        and record.decision is AssetDecision.APPROVED
        and record.ai_provenance is not None
        and not (
            record.ai_provenance.originality_reviewed
            and record.ai_provenance.protected_branding_reviewed
        )
    ):
        return AssetPolicyResult(
            AssetDecision.NEEDS_REVIEW,
            (
                "AI output requires recorded originality and protected-brand reviews before approval.",
            ),
        )
    if record.decision is not AssetDecision.APPROVED:
        return AssetPolicyResult(
            record.decision,
            record.decision_reasons
            or ("The persisted asset decision is not approved.",),
        )

    evidence = record.license_evidence
    attribution_notice = None
    if evidence is not None and evidence.attribution_required:
        attribution_notice = evidence.attribution_text
    return AssetPolicyResult(
        AssetDecision.APPROVED,
        ("All source, license, provenance, and scope checks passed.",),
        attribution_notice=attribution_notice,
    )


def _rejection_reasons(record: AssetRecord, scope: UsageScope) -> List[str]:
    reasons = []
    evidence = record.license_evidence
    generated_types = {
        AssetSourceType.AI_GENERATED,
        AssetSourceType.CODE_GENERATED,
    }
    external_types = {
        AssetSourceType.FREE_COMMERCIAL_USE,
        AssetSourceType.OPEN_SOURCE,
        AssetSourceType.PUBLIC_DOMAIN,
    }
    if record.source_type is AssetSourceType.REFERENCE_MEDIA:
        reasons.append("Reference media cannot be promoted into the reusable asset registry.")
    if record.copied_reference_content:
        reasons.append("Copied reference content is prohibited.")
    if record.contains_protected_branding:
        reasons.append("Protected seller branding is prohibited.")
    if record.cost_cents != 0:
        reasons.append("Only zero-paid assets are eligible for Phase 2 approval.")
    if not record.source_url.strip() or not record.creator.strip():
        reasons.append("The asset source and creator must be recorded.")
    elif record.source_type in external_types and not _is_public_https(
        record.source_url
    ):
        reasons.append("External asset sources must use public HTTPS URLs.")
    elif record.source_type in generated_types and not record.source_url.startswith(
        "generated://"
    ):
        reasons.append("Generated assets require a generated:// provenance source.")
    if record.source_type not in generated_types and record.license_id == "generated":
        reasons.append("Only generated assets may use the generated license binding.")
    if record.license_id not in APPROVED_LICENSES:
        reasons.append("The asset license is missing, ambiguous, or not approved.")
    if evidence is None:
        reasons.append("License evidence is required.")
    else:
        if not evidence.evidence_url.strip():
            reasons.append("License evidence must include its source URL.")
        elif record.source_type in external_types and not _is_public_https(
            evidence.evidence_url
        ):
            reasons.append("External license evidence must use a public HTTPS URL.")
        if evidence.source_verified is not True:
            reasons.append("The asset source could not be verified.")
        if evidence.commercial_use is not True:
            reasons.append("Commercial-use permission is absent or ambiguous.")
        if evidence.modification_allowed is None:
            reasons.append("Modification permission is ambiguous.")
        if evidence.etsy_compatible is not True:
            reasons.append("The license conflicts with Etsy distribution.")
        if evidence.attribution_required and (
            not evidence.attribution_text.strip()
            or not evidence.attribution_can_be_satisfied
        ):
            reasons.append("Required attribution cannot be satisfied.")
        if scope in {
            UsageScope.CUSTOMER_FILE_REDISTRIBUTED,
            UsageScope.PRODUCT_EMBEDDED,
        } and evidence.redistribution_allowed is not True:
            reasons.append(
                "Redistribution is prohibited or ambiguous for {}.".format(scope.value)
            )
    if scope not in record.permitted_scopes:
        reasons.append("Asset is not permitted for {}.".format(scope.value))
    if record.source_type is AssetSourceType.AI_GENERATED:
        if record.visual_purpose is VisualPurpose.REQUIRED_TEXT:
            reasons.append("AI assets cannot provide required deterministic text.")
        if record.ai_provenance is None:
            reasons.append("AI-generated assets require complete generation provenance.")
        elif scope not in record.ai_provenance.allowed_usage:
            reasons.append("AI provenance does not allow {}.".format(scope.value))
        if record.code_provenance is not None:
            reasons.append("AI assets cannot claim code-generated provenance.")
    elif record.ai_provenance is not None:
        reasons.append("Only AI-generated assets may carry AI provenance.")
    if record.source_type is AssetSourceType.CODE_GENERATED:
        if record.code_provenance is None:
            reasons.append("Code-generated assets require complete generation provenance.")
        if record.ai_provenance is not None:
            reasons.append("Code-generated assets cannot claim AI provenance.")
    elif record.code_provenance is not None:
        reasons.append("Only code-generated assets may carry code provenance.")
    return reasons


def _is_public_https(url: str) -> bool:
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError:
        return False
    if not (
        parsed.scheme.lower() == "https"
        and bool(parsed.hostname)
        and parsed.username is None
        and parsed.password is None
        and port in {None, 443}
        and not parsed.fragment
    ):
        return False
    host = (parsed.hostname or "").lower().rstrip(".")
    if host == "localhost" or host.endswith(".localhost"):
        return False
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return True


def _quarantine_reasons(record: AssetRecord, file_path: Optional[Path]) -> List[str]:
    reasons = []
    if record.media_type != "image/png":
        reasons.append("Phase 2 supports technical approval only for image/png assets.")
    if record.technical_quality_passed is False:
        reasons.append("The asset failed technical quality inspection.")
    if record.ai_provenance is not None and (
        record.ai_provenance.output_sha256 != record.content_sha256
    ):
        reasons.append("AI output hash does not match the registered content hash.")
    if record.code_provenance is not None and (
        record.code_provenance.output_sha256 != record.content_sha256
    ):
        reasons.append("Code output hash does not match the registered content hash.")
    if file_path is not None:
        path = Path(file_path)
        if path.is_symlink():
            reasons.append("Registered asset file is a symlink.")
        elif not path.is_file():
            reasons.append("Registered asset file is missing.")
        else:
            size_bytes = path.stat().st_size
            if size_bytes != record.size_bytes:
                reasons.append("Registered asset file size does not match its record.")
            if size_bytes > MAX_ASSET_BYTES:
                reasons.append("Registered asset exceeds the maximum allowed byte size.")
            else:
                try:
                    content = path.read_bytes()
                    validate_png_bytes(content)
                except (OSError, TypeError, ValueError):
                    reasons.append(
                        "Registered asset is not a structurally valid bounded PNG."
                    )
                else:
                    if hashlib.sha256(content).hexdigest() != record.content_sha256:
                        reasons.append(
                            "Registered asset file hash does not match its record."
                        )
    return reasons


__all__ = ("APPROVED_LICENSES", "AssetGateError", "evaluate_asset")
