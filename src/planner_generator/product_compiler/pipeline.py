from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from planner_generator.assets.models import UsageScope
from planner_generator.assets.policy import AssetGateError
from planner_generator.artifacts.hashing import canonical_json_bytes, sha256_file
from planner_generator.artifacts.models import ArtifactManifest
from planner_generator.artifacts.store import ArtifactStore
from planner_generator.product_compiler.renderer import CanonicalRenderCoordinator
from planner_generator.product_specification.claims import CLAIM_CAPABILITY_REQUIREMENTS
from planner_generator.product_specification.validation import validate_product_specification
from planner_generator.quality import (
    ClaimEvidence,
    QAResult,
    QualityReport,
    Severity,
    verify_claim_evidence,
)
from planner_generator.workflow.context import ResolvedProductContext, resolve_product_context
from planner_generator.workflow.state import RunStage, write_run_state


@dataclass(frozen=True)
class CompilationResult:
    context: ResolvedProductContext
    artifact_manifest: ArtifactManifest
    manifest_path: Path
    quality_report: QualityReport
    quality_report_path: Path
    contact_sheet_path: Path
    claim_evidence: tuple[ClaimEvidence, ...]


def compile_product(
    specification,
    output_root: str | Path,
    run_id: str | None = None,
    coordinator: CanonicalRenderCoordinator | None = None,
    asset_registry=None,
    asset_root: str | Path | None = None,
) -> CompilationResult:
    """Compile one immutable specification through the only canonical render path."""

    validate_product_specification(specification)
    _authorize_declared_assets(specification, asset_registry, asset_root)
    context = resolve_product_context(specification, output_root, run_id=run_id)
    store = ArtifactStore(context.paths)
    workflow_state_path = context.paths.prepare_destination(
        context.paths.workflow_state_path
    )
    write_run_state(workflow_state_path, RunStage.VALIDATED)
    write_run_state(workflow_state_path, RunStage.RENDERING)
    render_result = (coordinator or CanonicalRenderCoordinator()).render(context, store)
    write_run_state(workflow_state_path, RunStage.RENDERED)

    manifest = store.build_manifest(context.specification_sha256, render_result.assets)
    manifest_path = store.publish_manifest(manifest)
    claim_evidence, claim_results = _evaluate_requested_claims(context, manifest)
    report = QualityReport.from_results(
        spec_sha256=context.specification_sha256,
        artifact_manifest_sha256=sha256_file(manifest_path),
        results=(
            QAResult(
                policy_id="canonical-render-complete",
                passed=True,
                severity=Severity.HARD,
                score=1.0,
                message="Every declared format and page has a hash-bound canonical artifact.",
                evidence_refs=tuple(asset.asset_id for asset in manifest.assets),
            ),
            *claim_results,
        ),
        claim_evidence=claim_evidence,
    )
    quality_report_path = context.paths.prepare_destination(
        context.paths.quality_report_path
    )
    _atomic_write(quality_report_path, canonical_json_bytes(report.to_dict()))
    write_run_state(
        workflow_state_path,
        RunStage.QUALITY_EVALUATED,
        decision=report.decision.value,
    )
    return CompilationResult(
        context=context,
        artifact_manifest=manifest,
        manifest_path=manifest_path,
        quality_report=report,
        quality_report_path=quality_report_path,
        contact_sheet_path=render_result.contact_sheet_path,
        claim_evidence=claim_evidence,
    )


def _authorize_declared_assets(specification, asset_registry, asset_root) -> None:
    if not specification.assets:
        return
    if asset_registry is None:
        asset_ids = ", ".join(asset.asset_id for asset in specification.assets)
        raise AssetGateError(
            "Declared assets require an approved Phase 2 asset registry: {}.".format(asset_ids)
        )
    for asset in specification.assets:
        scope = UsageScope(asset.usage_scope)
        if scope is not UsageScope.PRODUCT_EMBEDDED:
            raise AssetGateError(
                "The canonical product compiler accepts only product_embedded assets; "
                "'{}' declares {}.".format(asset.asset_id, scope.value)
            )
        record = asset_registry.require_approved(asset.asset_id, scope)
        file_path = _resolve_registered_asset_path(asset_root, record.relative_path)
        record = asset_registry.require_approved(
            asset.asset_id, scope, file_path=file_path
        )
        mismatches = []
        if record.relative_path != asset.path:
            mismatches.append("path")
        if record.license_id != asset.license:
            mismatches.append("license")
        if record.source_type.value != asset.origin:
            mismatches.append("origin")
        if mismatches:
            raise AssetGateError(
                "Asset '{}' registry binding does not match specification fields: {}.".format(
                    asset.asset_id, ", ".join(mismatches)
                )
            )


def _resolve_registered_asset_path(asset_root, relative_path: str) -> Path:
    if asset_root is None:
        raise AssetGateError(
            "Declared product assets require an explicit asset root for byte verification."
        )
    root = Path(asset_root).absolute()
    if not root.is_dir():
        raise AssetGateError("The configured asset root is missing or not a directory.")
    candidate = root.joinpath(*relative_path.split("/"))
    try:
        candidate.absolute().relative_to(root)
    except ValueError as error:
        raise AssetGateError("Registered asset path escapes its asset root.") from error
    current = candidate
    while True:
        if current.is_symlink():
            raise AssetGateError("Registered asset paths cannot contain symlinks.")
        if current == current.parent:
            break
        current = current.parent
    return candidate


def _evaluate_requested_claims(context, manifest) -> tuple[tuple[ClaimEvidence, ...], tuple[QAResult, ...]]:
    evidence_items = []
    results = []
    for claim_id in sorted(context.specification.requested_claim_ids):
        alternatives = CLAIM_CAPABILITY_REQUIREMENTS.get(claim_id, ())
        capability = next(
            (item for item in alternatives if item in context.capabilities), None
        )
        candidates = _claim_artifacts(claim_id, context, manifest)
        claim_evidence = []
        if capability is not None:
            for asset in candidates:
                item = ClaimEvidence(
                    claim_id=claim_id,
                    supported_capability=capability,
                    product_revision=context.revision,
                    spec_sha256=context.specification_sha256,
                    artifact_id=asset.asset_id,
                    artifact_sha256=asset.sha256,
                    evidence_kind="canonical_artifact_verification",
                    page_numbers=tuple(range(1, len(context.pages) + 1)),
                )
                verify_claim_evidence(
                    item,
                    supported_capability=capability,
                    product_revision=context.revision,
                    spec_sha256=context.specification_sha256,
                    artifact_id=asset.asset_id,
                    artifact_sha256=asset.sha256,
                    supported_capabilities=context.capabilities,
                )
                claim_evidence.append(item)
        evidence_items.extend(claim_evidence)
        passed = bool(claim_evidence)
        results.append(
            QAResult(
                policy_id="claim-evidence-{}".format(claim_id.replace("_", "-")),
                passed=passed,
                severity=Severity.HARD,
                score=1.0 if passed else 0.0,
                message=(
                    "Claim '{}' has current hash-bound artifact evidence.".format(claim_id)
                    if passed
                    else "Claim '{}' has no supported current artifact evidence.".format(
                        claim_id
                    )
                ),
                evidence_refs=tuple(item.artifact_id for item in claim_evidence),
            )
        )
    return tuple(evidence_items), tuple(results)


def _claim_artifacts(claim_id, context, manifest):
    pdf_assets = tuple(
        asset for asset in manifest.assets if asset.kind == "canonical_pdf"
    )
    if claim_id == "printable":
        return pdf_assets
    if claim_id in {"hyperlinked", "hyperlinked_pdf"} and context.navigation:
        return pdf_assets
    if claim_id == "multi_format" and len(pdf_assets) > 1:
        return pdf_assets
    return ()


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=".{}-".format(path.name), suffix=".tmp", dir=str(path.parent)
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(temporary_path), str(path))
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        raise
