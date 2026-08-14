from __future__ import annotations

from pathlib import Path

import pytest

from planner_generator.cli.main import main


ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/fixtures/product_specs/minimal_multiformat.json"


def test_validate_product_spec_command_writes_no_artifacts(tmp_path, capsys):
    main(["validate-product-spec", "--spec", str(FIXTURE)])

    assert "valid" in capsys.readouterr().out.lower()
    assert list(tmp_path.iterdir()) == []


def test_render_foundation_fixture_routes_through_public_compiler(tmp_path, monkeypatch):
    calls = []

    class Result:
        manifest_path = tmp_path / "manifest.json"
        quality_report_path = tmp_path / "quality.json"
        contact_sheet_path = tmp_path / "contact.png"

    def fake_compile(specification, output_root, run_id=None, coordinator=None):
        calls.append((specification, Path(output_root), run_id, coordinator))
        return Result()

    monkeypatch.setattr("planner_generator.cli.main.compile_product", fake_compile)

    main(["render-foundation-fixture", "--spec", str(FIXTURE), "--output", str(tmp_path)])

    assert len(calls) == 1
    assert calls[0][0].purpose.value == "foundation_fixture"
    assert calls[0][1] == tmp_path


def test_foundation_render_does_not_generate_commercial_assets(tmp_path):
    main(["render-foundation-fixture", "--spec", str(FIXTURE), "--output", str(tmp_path)])

    forbidden = {".zip", ".txt"}
    assert not [path for path in tmp_path.rglob("*") if path.suffix in forbidden]
    assert not list(tmp_path.rglob("etsy_draft_payload.json"))
    assert not list(tmp_path.rglob("listing_asset_manifest.json"))


def test_cli_help_exposes_only_canonical_foundation_generation_command(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["--help"])

    assert exc_info.value.code == 0
    help_text = capsys.readouterr().out
    assert "validate-product-spec" in help_text
    assert "render-foundation-fixture" in help_text
    assert "build-bundle" not in help_text
    assert "generate-listing-assets" not in help_text
