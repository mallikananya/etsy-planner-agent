from __future__ import annotations

import json
import dataclasses
from pathlib import Path

import pytest

from planner_generator.campaign.models import MarketingAttempt
from planner_generator.campaign.pipeline import build_listing_package
from planner_generator.assets.models import UsageScope
from planner_generator.assets.policy import AssetGateError
from planner_generator.assets.registry import AssetRegistry, write_asset_registry
from planner_generator.quality.models import QAResult, Severity
from planner_generator.revision.engine import run_bounded_revision

from .helpers import write_verified_fixture
from tests.assets.helpers import CONTENT, approved_code_record


def test_revision_is_bounded_and_passes_after_a_supported_revision() -> None:
    calls: list[int] = []

    def build(attempt: int) -> MarketingAttempt:
        calls.append(attempt)
        return MarketingAttempt(attempt=attempt, campaign_id=f"candidate-{attempt}")

    def evaluate(candidate: MarketingAttempt):
        passed = candidate.attempt == 2
        return (
            QAResult(
                policy_id="campaign.hero_strength",
                passed=passed,
                severity=Severity.ADVISORY,
                score=1.0 if passed else 0.4,
                message="Hero passes." if passed else "Hero is too weak.",
            ),
        )

    outcome = run_bounded_revision(build=build, evaluate=evaluate, retry_budget=2)

    assert outcome.decision == "PASS"
    assert outcome.selected_attempt == 2
    assert calls == [1, 2]


def test_persistent_uncertainty_escalates_when_retry_budget_is_exhausted() -> None:
    outcome = run_bounded_revision(
        build=lambda attempt: MarketingAttempt(
            attempt=attempt, campaign_id=f"candidate-{attempt}"
        ),
        evaluate=lambda _candidate: (
            QAResult(
                policy_id="campaign.thumbnail_readability",
                passed=False,
                severity=Severity.ADVISORY,
                score=0.5,
                message="Thumbnail remains uncertain.",
                requires_human_review=True,
            ),
        ),
        retry_budget=2,
    )

    assert outcome.decision == "ESCALATE"
    assert len(outcome.attempts) == 3


def test_hard_failure_blocks_without_being_offset_by_scores() -> None:
    outcome = run_bounded_revision(
        build=lambda attempt: MarketingAttempt(
            attempt=attempt, campaign_id=f"candidate-{attempt}"
        ),
        evaluate=lambda _candidate: (
            QAResult(
                policy_id="campaign.claim_evidence",
                passed=False,
                severity=Severity.HARD,
                score=0.0,
                message="Unsupported claim.",
            ),
            QAResult(
                policy_id="campaign.visual_score",
                passed=True,
                severity=Severity.ADVISORY,
                score=1.0,
                message="Visual score passes.",
            ),
        ),
        retry_budget=5,
    )

    assert outcome.decision == "BLOCK"
    assert len(outcome.attempts) == 1


def test_pipeline_writes_complete_lightweight_listing_package_without_publishables(
    tmp_path: Path,
) -> None:
    manifest_path = write_verified_fixture(tmp_path / "input")
    original_hashes = {
        path.name: path.read_bytes()
        for path in manifest_path.parent.glob("*.svg")
    }

    result = build_listing_package(
        manifest_path=manifest_path,
        output_root=tmp_path / "output",
        run_id="phase5-smoke",
    )

    package = json.loads(result.package_manifest_path.read_text(encoding="utf-8"))
    assert result.decision == "PASS"
    assert package["product_name"] == "Academic Focus Planner"
    assert len(package["listing"]["tags"]) == 13
    assert package["verification"]["decision"] == "PASS"
    assert result.showroom_path.is_file()
    assert result.mockup_contact_sheet_path.is_file()
    assert result.carousel_contact_sheet_path.is_file()
    assert result.gallery_simulation_path.is_file()
    assert result.mobile_thumbnail_path.is_file()
    assert not tuple((tmp_path / "output").rglob("*.pdf"))
    assert not tuple((tmp_path / "output").rglob("*.zip"))
    assert not tuple((tmp_path / "output").rglob("etsy-draft*"))
    assert all(path.read_bytes() == original_hashes[path.name] for path in manifest_path.parent.glob("*.svg"))


def test_pipeline_rejects_unregistered_marketing_assets(tmp_path: Path) -> None:
    manifest_path = write_verified_fixture(
        tmp_path / "input", marketing_asset_ids=["unknown-lifestyle-photo"]
    )

    with pytest.raises(ValueError, match="asset registry"):
        build_listing_package(
            manifest_path=manifest_path,
            output_root=tmp_path / "output",
            run_id="phase5-smoke",
        )


def test_approved_marketing_asset_and_required_attribution_propagate(tmp_path: Path) -> None:
    evidence = dataclasses.replace(
        approved_code_record().license_evidence,
        attribution_required=True,
        attribution_text="Ornament by Atelier Aurelia code generator.",
    )
    record = approved_code_record(license_evidence=evidence)
    asset_root = tmp_path / "assets"
    asset_path = asset_root / record.relative_path
    asset_path.parent.mkdir(parents=True)
    asset_path.write_bytes(CONTENT)
    registry_path = write_asset_registry(
        AssetRegistry((record,)), tmp_path / "asset-registry.json"
    )
    manifest_path = write_verified_fixture(
        tmp_path / "input", marketing_asset_ids=[record.asset_id]
    )

    result = build_listing_package(
        manifest_path=manifest_path,
        output_root=tmp_path / "output",
        run_id="licensed-asset",
        asset_registry_path=registry_path,
        asset_root=asset_root,
    )

    package = json.loads(result.package_manifest_path.read_text(encoding="utf-8"))
    report_path = result.package_manifest_path.parent / package["reports"]["asset_license"]
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["decision"] == "PASS"
    assert report["assets"][0]["usage_scope"] == UsageScope.MARKETING_ONLY.value
    assert report["attribution_notices"] == [
        "Ornament by Atelier Aurelia code generator."
    ]


def test_asset_without_marketing_scope_is_rejected(tmp_path: Path) -> None:
    record = approved_code_record(permitted_scopes=(UsageScope.PRODUCT_EMBEDDED,))
    asset_root = tmp_path / "assets"
    asset_path = asset_root / record.relative_path
    asset_path.parent.mkdir(parents=True)
    asset_path.write_bytes(CONTENT)
    registry_path = write_asset_registry(
        AssetRegistry((record,)), tmp_path / "asset-registry.json"
    )
    manifest_path = write_verified_fixture(
        tmp_path / "input", marketing_asset_ids=[record.asset_id]
    )

    with pytest.raises(AssetGateError, match="marketing_only"):
        build_listing_package(
            manifest_path=manifest_path,
            output_root=tmp_path / "output",
            run_id="wrong-scope",
            asset_registry_path=registry_path,
            asset_root=asset_root,
        )
