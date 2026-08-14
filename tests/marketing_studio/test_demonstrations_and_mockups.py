from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from planner_generator.campaign.loader import load_verified_product_manifest
from planner_generator.demonstrations.renderer import render_demonstrations
from planner_generator.mockups.composer import compose_mockups

from .helpers import write_verified_fixture


def test_demonstrations_use_exact_source_template_and_known_sections(tmp_path: Path) -> None:
    manifest_path = write_verified_fixture(tmp_path / "input")
    manifest = load_verified_product_manifest(manifest_path)

    results = render_demonstrations(
        manifest,
        input_root=manifest_path.parent,
        output_root=tmp_path / "output" / "demonstrations",
    )

    demonstration = results[0]
    assert demonstration.source_page_id == "weekly-schedule"
    assert demonstration.template_id == "weekly_academic_schedule.v1"
    assert demonstration.format_id == "us_letter_print.v1"
    assert demonstration.source_sha256 == manifest.pages[0].sha256
    assert demonstration.output_sha256 == hashlib.sha256(
        demonstration.output_path.read_bytes()
    ).hexdigest()
    svg = demonstration.output_path.read_text(encoding="utf-8")
    assert "Submit essay" in svg
    assert manifest.pages[0].sha256 in svg


def test_demonstration_cannot_add_a_section_absent_from_customer_page(tmp_path: Path) -> None:
    manifest_path = write_verified_fixture(tmp_path / "input")
    payload = manifest_path.read_text(encoding="utf-8").replace(
        '"priorities": [', '"invented_bonus_section": ['
    )
    manifest_path.write_text(payload, encoding="utf-8")

    with pytest.raises(ValueError, match="absent"):
        load_verified_product_manifest(manifest_path)


def test_mockups_embed_exact_product_or_demonstration_artifacts_with_provenance(
    tmp_path: Path,
) -> None:
    manifest_path = write_verified_fixture(tmp_path / "input")
    manifest = load_verified_product_manifest(manifest_path)
    demonstrations = render_demonstrations(
        manifest,
        input_root=manifest_path.parent,
        output_root=tmp_path / "output" / "demonstrations",
    )

    mockups = compose_mockups(
        manifest,
        demonstrations=demonstrations,
        input_root=manifest_path.parent,
        output_root=tmp_path / "output" / "mockups",
    )

    assert {item.mockup_type for item in mockups}.issuperset(
        {"tablet_hero", "printable_stack", "feature_demonstration", "digital_print_comparison"}
    )
    for mockup in mockups:
        assert mockup.source_artifact_ids
        assert len(mockup.source_artifact_ids) == len(mockup.source_sha256s)
        assert hashlib.sha256(mockup.output_path.read_bytes()).hexdigest() == mockup.output_sha256
        content = mockup.output_path.read_text(encoding="utf-8")
        for digest in mockup.source_sha256s:
            assert digest in content


def test_source_hash_mismatch_stops_before_demonstration_or_mockup_render(
    tmp_path: Path,
) -> None:
    manifest_path = write_verified_fixture(tmp_path / "input")
    (manifest_path.parent / "page-01-weekly.svg").write_text("tampered", encoding="utf-8")

    with pytest.raises(ValueError, match="hash"):
        load_verified_product_manifest(manifest_path)


def test_svg_external_css_resource_is_rejected(tmp_path: Path) -> None:
    manifest_path = write_verified_fixture(tmp_path / "input")
    page_path = manifest_path.parent / "page-01-weekly.svg"
    malicious = page_path.read_text(encoding="utf-8").replace(
        '<rect width="800"', '<style>@import url(https://attacker.invalid/font.css);</style><rect width="800"'
    )
    page_path.write_text(malicious, encoding="utf-8")
    digest = hashlib.sha256(page_path.read_bytes()).hexdigest()
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    payload["pages"][0]["sha256"] = digest
    payload["claims"][0]["evidence"]["artifact_sha256"] = digest
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="forbidden element 'style'"):
        load_verified_product_manifest(manifest_path)


def test_hidden_svg_text_cannot_satisfy_visible_text_ledger(tmp_path: Path) -> None:
    manifest_path = write_verified_fixture(tmp_path / "input")
    page_path = manifest_path.parent / "page-01-weekly.svg"
    content = page_path.read_text(encoding="utf-8").replace(
        ">Academic Focus Planner</text>",
        ' display="none">Academic Focus Planner</text>',
    )
    page_path.write_text(content, encoding="utf-8")
    digest = hashlib.sha256(page_path.read_bytes()).hexdigest()
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    payload["pages"][0]["sha256"] = digest
    payload["claims"][0]["evidence"]["artifact_sha256"] = digest
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="visible_text ledger"):
        load_verified_product_manifest(manifest_path)


def test_aggregate_page_byte_budget_is_enforced(tmp_path: Path, monkeypatch) -> None:
    from planner_generator.campaign import loader

    manifest_path = write_verified_fixture(tmp_path / "input")
    monkeypatch.setattr(loader, "MAX_TOTAL_PAGE_BYTES", 100)

    with pytest.raises(ValueError, match="aggregate marketing byte limit"):
        load_verified_product_manifest(manifest_path)


def test_intermediate_artifact_directory_symlink_is_rejected(tmp_path: Path) -> None:
    manifest_path = write_verified_fixture(tmp_path / "input")
    outside = tmp_path / "outside"
    outside.mkdir()
    source = manifest_path.parent / "page-01-weekly.svg"
    outside_page = outside / "page.svg"
    outside_page.write_bytes(source.read_bytes())
    (manifest_path.parent / "nested").symlink_to(outside, target_is_directory=True)
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    payload["pages"][0]["relative_path"] = "nested/page.svg"
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="symlink"):
        load_verified_product_manifest(manifest_path)
