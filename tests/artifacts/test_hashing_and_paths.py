from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from planner_generator.artifacts import ProductRunPaths, canonical_json_bytes, sha256_file


def test_canonical_json_is_stable_independent_of_mapping_order() -> None:
    left = {"z": [3, 2, 1], "a": {"y": True, "x": None}}
    right = {"a": {"x": None, "y": True}, "z": [3, 2, 1]}

    assert canonical_json_bytes(left) == canonical_json_bytes(right)
    assert canonical_json_bytes(left) == b'{"a":{"x":null,"y":true},"z":[3,2,1]}'


def test_file_sha256_hashes_exact_bytes(tmp_path: Path) -> None:
    content = b"same-looking text\r\nwith exact bytes\x00"
    path = tmp_path / "asset.bin"
    path.write_bytes(content)

    assert sha256_file(path) == hashlib.sha256(content).hexdigest()


def test_product_run_paths_match_phase_one_layout(tmp_path: Path) -> None:
    paths = ProductRunPaths(tmp_path / "output", "weekly-kit", "r1", "run-001")
    expected_root = tmp_path / "output" / "weekly-kit" / "revisions" / "r1" / "runs" / "run-001"

    assert paths.product_root == tmp_path / "output" / "weekly-kit"
    assert paths.revision_root == tmp_path / "output" / "weekly-kit" / "revisions" / "r1"
    assert paths.run_root == expected_root
    assert paths.pdf_path("us-letter") == expected_root / "canonical" / "pdf" / "us-letter" / "weekly-kit.pdf"
    assert paths.preview_path("a4", 1) == expected_root / "canonical" / "previews" / "a4" / "page-0001.png"
    assert paths.minimal_contact_sheet_path == expected_root / "review" / "minimal-contact-sheet.png"
    assert paths.artifact_manifest_path == expected_root / "manifests" / "artifact-manifest.json"
    assert paths.quality_report_path == expected_root / "manifests" / "quality-report.json"
    assert paths.workflow_state_path == expected_root / "workflow" / "state.json"


@pytest.mark.parametrize("coordinate", ["../escape", "has/slash", "UPPER", "", ".hidden"])
def test_unsafe_path_coordinates_are_rejected(tmp_path: Path, coordinate: str) -> None:
    with pytest.raises(ValueError):
        ProductRunPaths(tmp_path, coordinate, "r1", "run-001")


def test_invalid_format_or_page_number_is_rejected(tmp_path: Path) -> None:
    paths = ProductRunPaths(tmp_path, "weekly-kit", "r1", "run-001")

    with pytest.raises(ValueError, match="format_id"):
        paths.pdf_path("../../escape")
    with pytest.raises(ValueError, match="page_number"):
        paths.preview_path("us-letter", 0)
