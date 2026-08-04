from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PHASE6_ROOTS = (
    ROOT / "src" / "planner_generator" / "orchestration",
    ROOT / "src" / "planner_generator" / "opportunities",
    ROOT / "src" / "planner_generator" / "observability",
    ROOT / "src" / "planner_generator" / "final_review",
)
FORBIDDEN = (
    "planner_generator.bundle_builder",
    "planner_generator.copywriting_engine",
    "planner_generator.etsy_integration",
    "planner_generator.etsy_publisher",
    "planner_generator.market_intelligence",
    "planner_generator.preview_mockup_renderer",
    "planner_generator.seo",
)


def test_phase6_has_no_legacy_market_seo_or_etsy_dependencies() -> None:
    violations = []
    for root in PHASE6_ROOTS:
        for path in root.rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module]
                for name in names:
                    if name.startswith(FORBIDDEN):
                        violations.append("{} imports {}".format(path.relative_to(ROOT), name))
    assert violations == []


def test_phase6_never_discovers_latest_or_fallback_artifacts() -> None:
    violations = []
    for root in PHASE6_ROOTS:
        for path in root.rglob("*.py"):
            text = path.read_text(encoding="utf-8").lower()
            if 'glob("*' in text or "rglob(" in text or '"latest"' in text or "'latest'" in text:
                violations.append(str(path.relative_to(ROOT)))
    assert violations == []
