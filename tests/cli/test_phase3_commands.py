from __future__ import annotations

import json
from pathlib import Path

import pytest

from planner_generator.cli.main import main

from tests.product_design.helpers import FAMILY_CASES, build_specification


def test_phase3_commands_are_public_without_commercial_entrypoints(capsys) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--help"])

    assert exc_info.value.code == 0
    help_text = capsys.readouterr().out
    assert "validate-design-platform" in help_text
    assert "render-design-samples" in help_text
    assert "build-bundle" not in help_text
    assert "generate-listing-assets" not in help_text
    assert "submit-etsy-draft" not in help_text


def test_validate_design_platform_loads_all_registries_without_writes(
    tmp_path: Path, capsys
) -> None:
    main(["validate-design-platform"])

    output = capsys.readouterr().out
    assert "3 product families" in output
    assert "3 content profiles" in output
    assert "3 design profiles" in output
    assert "production templates" in output
    assert list(tmp_path.iterdir()) == []


def test_render_design_samples_writes_only_lightweight_phase3_outputs(
    tmp_path: Path, capsys
) -> None:
    spec_path = tmp_path / "phase3-spec.json"
    spec_path.write_text(
        json.dumps(build_specification(*FAMILY_CASES[0]).to_dict()),
        encoding="utf-8",
    )
    output = tmp_path / "output"

    main(
        [
            "render-design-samples",
            "--spec",
            str(spec_path),
            "--output",
            str(output),
        ]
    )

    console = capsys.readouterr().out
    assert "Resolved design plan:" in console
    assert "Compatibility report:" in console
    assert "Selection report:" in console
    assert "Minimal contact sheet:" in console
    assert not tuple(output.rglob("*.pdf"))
    assert not tuple(output.rglob("*.zip"))
    assert not tuple(output.rglob("etsy*"))


def test_render_design_samples_rejects_symlinked_manifest_directory(
    tmp_path: Path,
) -> None:
    specification = build_specification(*FAMILY_CASES[0])
    spec_path = tmp_path / "phase3-spec.json"
    spec_path.write_text(json.dumps(specification.to_dict()), encoding="utf-8")
    output = tmp_path / "output"
    run_root = (
        output
        / specification.identity.product_id
        / "revisions"
        / specification.revision
        / "runs"
        / "phase3-sample"
    )
    run_root.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (run_root / "manifests").symlink_to(outside, target_is_directory=True)

    with pytest.raises(ValueError, match="symlink"):
        main(
            [
                "render-design-samples",
                "--spec",
                str(spec_path),
                "--output",
                str(output),
            ]
        )

    assert list(outside.iterdir()) == []
