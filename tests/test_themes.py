from pathlib import Path

import pytest

from planner_generator.rendering.design_system import design_system_from_theme
from planner_generator.theme_engine.loader import load_theme
from planner_generator.theme_engine.validation import REQUIRED_COLOR_KEYS


ROOT = Path(__file__).resolve().parents[1]
THEME_PATHS = sorted((ROOT / "themes").glob("*.json"))


@pytest.mark.parametrize("theme_path", THEME_PATHS, ids=lambda path: path.stem)
def test_theme_loads_with_required_design_tokens(theme_path):
    theme = load_theme(theme_path)

    assert theme.id == theme_path.stem
    assert REQUIRED_COLOR_KEYS.issubset(theme.colors)
    assert theme.spacing_value("page_margin", 0) > 0


@pytest.mark.parametrize("theme_path", THEME_PATHS, ids=lambda path: path.stem)
def test_each_theme_resolves_canonical_render_tokens(theme_path):
    theme = load_theme(theme_path)
    system = design_system_from_theme(theme, brand_name="Accepted Brand")

    assert system.brand_name == "Accepted Brand"
    assert system.palette.paper == theme.colors["background"]
    assert system.palette.ink == theme.colors["heading"]
