from __future__ import annotations

import json
from pathlib import Path

import pytest

from planner_generator.cli.main import main


ROOT = Path(__file__).resolve().parents[2]
REFERENCE_FIXTURES = ROOT / "tests" / "reference_corpus" / "fixtures"


def test_phase2_commands_are_public_without_reenabling_commercial_generation(capsys) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--help"])

    assert exc_info.value.code == 0
    help_text = capsys.readouterr().out
    assert "validate-reference-corpus" in help_text
    assert "build-reference-intelligence" in help_text
    assert "validate-asset-registry" in help_text
    assert "build-bundle" not in help_text
    assert "generate-listing-assets" not in help_text
    assert "submit-etsy-draft" not in help_text


def test_validate_reference_corpus_is_read_only(tmp_path: Path, capsys) -> None:
    main(
        [
            "validate-reference-corpus",
            "--sources",
            str(REFERENCE_FIXTURES / "phase2_sources.yaml"),
        ]
    )

    assert "5 sources" in capsys.readouterr().out
    assert list(tmp_path.iterdir()) == []


def test_build_reference_intelligence_generates_structured_registry_and_four_docs(
    tmp_path: Path, capsys
) -> None:
    main(
        [
            "build-reference-intelligence",
            "--sources",
            str(REFERENCE_FIXTURES / "phase2_sources.yaml"),
            "--snapshot-map",
            str(REFERENCE_FIXTURES / "snapshot_map.json"),
            "--snapshot-root",
            str(REFERENCE_FIXTURES),
            "--retrieved-on",
            "2026-08-03",
            "--output",
            str(tmp_path),
        ]
    )

    registry_path = tmp_path / "reference-registry.json"
    payload = json.loads(registry_path.read_text(encoding="utf-8"))
    assert len(payload["records"]) == 5
    assert {path.name for path in (tmp_path / "docs").glob("*.md")} == {
        "reference_corpus.md",
        "reference_matrix.md",
        "commercial_patterns.md",
        "atelier_aurelia_quality_standard.md",
    }
    assert "Reference registry:" in capsys.readouterr().out


def test_validate_phase3_code_generated_asset_registry(capsys) -> None:
    main(
        [
            "validate-asset-registry",
            "--registry",
            str(ROOT / "specs" / "assets" / "registry.json"),
        ]
    )

    assert "3 registered assets" in capsys.readouterr().out


def test_build_reference_intelligence_rejects_snapshot_path_escape(
    tmp_path: Path,
) -> None:
    snapshot_map = tmp_path / "snapshot-map.json"
    configured = json.loads(
        (REFERENCE_FIXTURES / "snapshot_map.json").read_text(encoding="utf-8")
    )
    configured["etsy-listing-planner"] = "../outside.html"
    snapshot_map.write_text(json.dumps(configured), encoding="utf-8")

    with pytest.raises(ValueError, match="snapshot|relative|escape"):
        main(
            [
                "build-reference-intelligence",
                "--sources",
                str(REFERENCE_FIXTURES / "phase2_sources.yaml"),
                "--snapshot-map",
                str(snapshot_map),
                "--snapshot-root",
                str(REFERENCE_FIXTURES),
                "--retrieved-on",
                "2026-08-03",
                "--output",
                str(tmp_path / "output"),
            ]
        )
