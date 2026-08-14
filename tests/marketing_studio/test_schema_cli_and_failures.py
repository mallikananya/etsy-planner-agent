from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
from pathlib import Path

import pytest

from planner_generator.campaign.loader import load_verified_product_manifest
from planner_generator.campaign.pipeline import build_listing_package
from planner_generator.cli.main import main
from planner_generator.visual_quality.evaluator import evaluate_campaign

from .test_campaign_copy_and_quality import _campaign


ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "marketing_studio" / "verified-product-manifest.json"


def test_verified_fixture_and_package_match_published_schemas(tmp_path: Path) -> None:
    jsonschema = pytest.importorskip("jsonschema")
    input_payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    input_schema = json.loads(
        (ROOT / "schemas" / "verified_product_manifest.schema.json").read_text(encoding="utf-8")
    )
    jsonschema.validate(input_payload, input_schema)

    result = build_listing_package(
        manifest_path=FIXTURE,
        output_root=tmp_path,
        run_id="schema-smoke",
    )
    package_payload = json.loads(result.package_manifest_path.read_text(encoding="utf-8"))
    package_schema = json.loads(
        (ROOT / "schemas" / "listing_package.schema.json").read_text(encoding="utf-8")
    )
    jsonschema.validate(package_payload, package_schema)


def test_listing_package_schema_rejects_empty_mockup_and_missing_report(tmp_path: Path) -> None:
    jsonschema = pytest.importorskip("jsonschema")
    result = build_listing_package(
        manifest_path=FIXTURE,
        output_root=tmp_path,
        run_id="invalid-schema",
    )
    payload = json.loads(result.package_manifest_path.read_text(encoding="utf-8"))
    schema = json.loads(
        (ROOT / "schemas" / "listing_package.schema.json").read_text(encoding="utf-8")
    )

    empty_mockup = copy.deepcopy(payload)
    empty_mockup["mockups"] = [{}]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(empty_mockup, schema)

    missing_report = copy.deepcopy(payload)
    del missing_report["reports"]["visual_qa"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(missing_report, schema)


def test_visual_quality_schema_rejects_invalid_result_contract(tmp_path: Path) -> None:
    jsonschema = pytest.importorskip("jsonschema")
    result = build_listing_package(
        manifest_path=FIXTURE,
        output_root=tmp_path,
        run_id="invalid-quality-schema",
    )
    package = json.loads(result.package_manifest_path.read_text(encoding="utf-8"))
    report_path = result.package_manifest_path.parent / package["reports"]["visual_qa"]
    report = json.loads(report_path.read_text(encoding="utf-8"))
    schema = json.loads(
        (ROOT / "schemas" / "visual_quality_report.schema.json").read_text(encoding="utf-8")
    )

    invalid = copy.deepcopy(report)
    invalid["results"][0]["severity"] = "UNKNOWN"
    invalid["results"][0]["unexpected"] = True
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(invalid, schema)


def test_cli_validates_and_builds_only_local_listing_package(tmp_path: Path, capsys) -> None:
    main(["validate-marketing-input", "--manifest", str(FIXTURE)])
    assert "Marketing input valid" in capsys.readouterr().out

    main(
        [
            "build-listing-package",
            "--manifest",
            str(FIXTURE),
            "--output",
            str(tmp_path),
            "--run-id",
            "cli-smoke",
        ]
    )
    output = capsys.readouterr().out
    assert "no product or Etsy draft was generated" in output
    assert "Listing package manifest:" in output
    assert not tuple(tmp_path.rglob("*.pdf"))
    assert not tuple(tmp_path.rglob("*.zip"))


def test_same_input_produces_byte_identical_package_manifests(tmp_path: Path) -> None:
    first = build_listing_package(
        manifest_path=FIXTURE,
        output_root=tmp_path / "one",
        run_id="deterministic",
    )
    second = build_listing_package(
        manifest_path=FIXTURE,
        output_root=tmp_path / "two",
        run_id="deterministic",
    )

    assert hashlib.sha256(first.package_manifest_path.read_bytes()).digest() == hashlib.sha256(
        second.package_manifest_path.read_bytes()
    ).digest()


def test_visible_proof_must_be_the_exact_claim_evidence_artifact(tmp_path: Path) -> None:
    manifest, campaign = _campaign(tmp_path)
    mockup = campaign.mockups[0]
    invalid = dataclasses.replace(
        mockup,
        canonical_source_artifact_ids=("page-weekly-letter",),
        canonical_page_sha256s=(manifest.pages[0].sha256,),
    )
    corrupted = dataclasses.replace(
        campaign,
        mockups=(invalid, *campaign.mockups[1:]),
    )

    report = evaluate_campaign(manifest, corrupted)

    evidence = next(item for item in report.results if item.policy_id == "campaign.claim_evidence")
    assert evidence.passed is False
    assert report.decision.value == "BLOCK"


def test_render_failure_never_writes_final_package_manifest(tmp_path: Path, monkeypatch) -> None:
    from planner_generator.campaign import pipeline

    def fail_render(*_args, **_kwargs):
        raise RuntimeError("renderer failed")

    monkeypatch.setattr(pipeline, "render_campaign", fail_render)
    with pytest.raises(RuntimeError, match="renderer failed"):
        build_listing_package(
            manifest_path=FIXTURE,
            output_root=tmp_path,
            run_id="failed-render",
        )

    assert not tuple(tmp_path.rglob("listing-package-manifest.json"))


def test_manifest_change_during_render_prevents_final_package(tmp_path: Path, monkeypatch) -> None:
    from planner_generator.campaign import pipeline

    manifest_path = tmp_path / "input" / "verified-product-manifest.json"
    manifest_path.parent.mkdir(parents=True)
    fixture_root = FIXTURE.parent
    for source in fixture_root.glob("*.svg"):
        (manifest_path.parent / source.name).write_bytes(source.read_bytes())
    manifest_path.write_bytes(FIXTURE.read_bytes())
    original_render = pipeline.render_campaign

    def mutate_then_render(*args, **kwargs):
        manifest_path.write_bytes(manifest_path.read_bytes() + b"\n")
        return original_render(*args, **kwargs)

    monkeypatch.setattr(pipeline, "render_campaign", mutate_then_render)
    with pytest.raises(ValueError, match="changed during"):
        build_listing_package(
            manifest_path=manifest_path,
            output_root=tmp_path / "output",
            run_id="changed-input",
        )

    assert not tuple((tmp_path / "output").rglob("listing-package-manifest.json"))


def test_static_fixture_is_an_explicit_nonproduction_verified_input() -> None:
    manifest = load_verified_product_manifest(FIXTURE)
    assert manifest.manifest_kind == "verified_product_fixture"
