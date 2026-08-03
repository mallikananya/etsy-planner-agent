from pathlib import Path

import pytest

from planner_generator.bundle_builder.batch import build_all
from planner_generator.exports.bundle_exporter import LegacyGenerationDisabledError


ROOT = Path(__file__).resolve().parents[1]


def test_legacy_batch_build_is_blocked_before_product_generation(tmp_path):
    themes_dir = tmp_path / "themes"
    themes_dir.mkdir()
    _copy(ROOT / "themes/muted_luxury.json", themes_dir / "muted_luxury.json")
    _copy(ROOT / "themes/elegant_monochrome.json", themes_dir / "elegant_monochrome.json")

    with pytest.raises(LegacyGenerationDisabledError):
        build_all(ROOT / "specs/bundles", themes_dir, tmp_path / "batch")

    assert not (tmp_path / "batch").exists()


def _copy(source: Path, destination: Path) -> None:
    destination.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
