from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src" / "planner_generator"
PHASE5 = (
    "demonstrations",
    "mockups",
    "campaign",
    "copy",
    "visual_quality",
    "revision",
)
FORBIDDEN = (
    "preview_mockup_renderer",
    "etsy_listing_asset_generator",
    "listing_assets",
    "copywriting_engine",
    "seo",
    "market_intelligence",
    "etsy_publisher",
    "etsy_integration",
    "product_generator",
    "product_generation",
)


def _imports(path: Path) -> tuple[str, ...]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return tuple(names)


def test_phase5_pipeline_does_not_depend_on_legacy_commercial_or_market_packages() -> None:
    for package in PHASE5:
        for path in (SOURCE / package).rglob("*.py"):
            imports = _imports(path)
            assert not any(
                f"planner_generator.{forbidden}" in imported
                for forbidden in FORBIDDEN
                for imported in imports
            ), f"{path} imports forbidden Phase 5 dependency: {imports}"


def test_phase5_does_not_expose_live_etsy_publication() -> None:
    cli = (SOURCE / "cli" / "main.py").read_text(encoding="utf-8")
    assert '"build-listing-package"' in cli
    assert '"publish-listing-package"' not in cli
