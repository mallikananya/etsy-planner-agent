"""Fixture-only Phase 1–5 runner used to verify orchestration without inventing Phase 4."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Tuple

from planner_generator.campaign.io import sha256_bytes
from planner_generator.campaign.loader import load_verified_product
from planner_generator.campaign.pipeline import build_listing_package

from .dependency_graph import PipelineStage
from .models import ArtifactBinding, FailureCode
from .queue import write_json
from .scheduler import StageExecution, StageFailure, StageRequest


class FoundationFixtureRunner:
    """Exercise the real Phase 5 pipeline, then escalate at the missing Phase 4 gate."""

    subsystem_version = "foundation-fixture-runner.v1"

    def __init__(self, repository_root: str | Path) -> None:
        self.repository_root = Path(repository_root).resolve()

    def execute_stage(self, request: StageRequest) -> StageExecution:
        try:
            manifest_path = resolve_repository_manifest(
                self.repository_root,
                request.candidate.verified_manifest_path,
            )
        except ValueError as error:
            raise StageFailure(FailureCode.PRODUCT_SPECIFICATION_CONFLICT, str(error)) from error
        loaded = load_verified_product(manifest_path)
        manifest = loaded.manifest
        if manifest.product_id != request.candidate.product_id:
            raise StageFailure(
                FailureCode.PRODUCT_SPECIFICATION_CONFLICT,
                "Opportunity product identity does not match the verified fixture.",
            )
        if manifest.manifest_kind != "verified_product_fixture":
            raise StageFailure(
                FailureCode.MISSING_PHASE4_VERIFIED_PRODUCT,
                "The foundation runner accepts only explicit fixtures; a Phase 4 runner is required for production.",
            )
        if request.stage is PipelineStage.CAMPAIGN:
            return self._campaign(request, manifest_path, manifest)
        if request.stage is PipelineStage.CAMPAIGN_QA:
            return self._campaign_qa(request)
        if request.stage is PipelineStage.RELEASE:
            raise StageFailure(
                FailureCode.MISSING_PHASE4_VERIFIED_PRODUCT,
                "Phase 4 customer files and release receipt are unavailable.",
            )
        return self._receipt(request, manifest)

    def _receipt(self, request: StageRequest, manifest: Any) -> StageExecution:
        payload: Dict[str, Any] = {
            "schema_version": "1.0",
            "mode": "verified_product_fixture_handoff",
            "stage": request.stage.value,
            "product_id": manifest.product_id,
            "revision": manifest.revision,
            "spec_sha256": manifest.spec_sha256,
            "artifact_manifest_sha256": manifest.artifact_manifest_sha256,
            "quality_report_sha256": manifest.quality_report_sha256,
            "verification_decision": manifest.verification_decision,
        }
        path = write_json(request.stage_output_root / "stage-receipt.json", payload)
        artifact_id = "product-qa" if request.stage is PipelineStage.PRODUCT_QA else "{}-receipt".format(request.stage.value)
        if request.stage is PipelineStage.PRODUCT_QA:
            product_sheet = write_json(
                request.stage_output_root / "product-contact-sheet-placeholder.json",
                {
                    "schema_version": "1.0",
                    "fixture_only": True,
                    "page_artifact_ids": [item.artifact_id for item in manifest.pages],
                },
            )
            artifacts = (
                _binding(artifact_id, request.stage, path, request.job_root),
                _binding("product-sheet", request.stage, product_sheet, request.job_root),
            )
        else:
            artifacts = (_binding(artifact_id, request.stage, path, request.job_root),)
        return StageExecution(
            stage=request.stage,
            artifacts=artifacts,
            qa_decision="PASS",
            qa_score_basis_points=9000,
            production_ready=False,
            metadata={
                "product_name": manifest.product_name,
                "formats": manifest.formats,
                "claim_ids": tuple(item.claim_id for item in manifest.claims),
                "page_count": len(manifest.pages),
            },
        )

    def _campaign(self, request: StageRequest, manifest_path: Path, manifest: Any) -> StageExecution:
        result = build_listing_package(
            manifest_path=manifest_path,
            output_root=request.stage_output_root,
            run_id="{}-marketing".format(request.run_id[:54]),
        )
        package = json.loads(result.package_manifest_path.read_text(encoding="utf-8"))
        marketing_root = result.package_manifest_path.parent
        hero_relative = package["carousel"][0]["output_path"]
        hero_path = marketing_root / hero_relative
        artifacts = (
            _binding("listing-package", request.stage, result.package_manifest_path, request.job_root),
            _binding("hero", request.stage, hero_path, request.job_root),
            _binding("carousel-sheet", request.stage, result.carousel_contact_sheet_path, request.job_root),
        )
        return StageExecution(
            stage=request.stage,
            artifacts=artifacts,
            qa_decision=result.decision,
            qa_score_basis_points=9000,
            production_ready=False,
            metadata={
                "product_name": manifest.product_name,
                "formats": manifest.formats,
                "claim_ids": tuple(item.claim_id for item in manifest.claims),
                "page_count": len(manifest.pages),
                "price_minor_units": package["listing"]["price_cents"],
                "currency": package["listing"]["price_currency"],
            },
        )

    def _campaign_qa(self, request: StageRequest) -> StageExecution:
        package_binding = next(
            (item for item in request.upstream_artifacts if item.artifact_id == "listing-package"),
            None,
        )
        if package_binding is None:
            raise StageFailure(FailureCode.MOCKUP_MISMATCH, "Campaign QA requires an explicit listing package artifact.")
        package_path = request.job_root / package_binding.relative_path
        if sha256_bytes(package_path.read_bytes()) != package_binding.sha256:
            raise StageFailure(FailureCode.MOCKUP_MISMATCH, "Listing package changed before campaign QA.")
        package = json.loads(package_path.read_text(encoding="utf-8"))
        marketing_root = package_path.parent
        report_names: Tuple[Tuple[str, str], ...] = (
            ("visual-qa", "visual_qa"),
            ("copy-qa", "copy_qa"),
            ("asset-license", "asset_license"),
            ("claim-evidence", "claim_evidence"),
        )
        artifacts = []
        for artifact_id, key in report_names:
            report_path = marketing_root / package["reports"][key]
            report = json.loads(report_path.read_text(encoding="utf-8"))
            if report.get("decision") != "PASS":
                raise StageFailure(FailureCode.LOW_VISUAL_CONFIDENCE, "Campaign report did not pass.")
            artifacts.append(_binding(artifact_id, request.stage, report_path, request.job_root))
        return StageExecution(
            stage=request.stage,
            artifacts=tuple(artifacts),
            qa_decision="PASS",
            qa_score_basis_points=9000,
            production_ready=False,
            metadata={},
        )


def _binding(artifact_id: str, stage: PipelineStage, path: Path, job_root: Path) -> ArtifactBinding:
    content = path.read_bytes()
    return ArtifactBinding(
        artifact_id=artifact_id,
        stage=stage,
        relative_path=path.relative_to(job_root).as_posix(),
        sha256=sha256_bytes(content),
    )


def resolve_repository_manifest(repository_root: str | Path, relative_path: str) -> Path:
    """Resolve a manifest below one repository root without following any symlink component."""
    root = Path(repository_root).resolve(strict=True)
    current = root
    for component in Path(relative_path).parts:
        current = current / component
        if current.is_symlink():
            raise ValueError("Manifest path cannot contain symlinks.")
    try:
        resolved = current.resolve(strict=True)
        resolved.relative_to(root)
    except (FileNotFoundError, ValueError) as error:
        raise ValueError("Manifest path escaped repository root or is missing.") from error
    if not resolved.is_file():
        raise ValueError("Manifest path must be a regular file.")
    return resolved
