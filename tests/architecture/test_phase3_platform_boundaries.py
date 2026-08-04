from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = ROOT / "src" / "planner_generator"
PHASE3_PACKAGES = (
    "product_families",
    "content_profiles",
    "creative_system",
    "templates",
    "format_adapters",
    "product_design",
)
FORBIDDEN_PHASE3_IMPORTS = (
    "planner_specs",
    "theme_engine",
    "brand_system",
    "product_generator.design_system",
    "market_intelligence",
    "seo",
    "campaign",
    "etsy",
    "reference_corpus.ingestion",
    "assets.acquisition",
    "assets.generation",
)


def _imports(path: Path) -> tuple[str, ...]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imported = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.append(node.module)
    return tuple(imported)


def test_compiler_and_canonical_renderer_do_not_select_or_load_phase3_designs() -> None:
    paths = (
        SOURCE_ROOT / "product_compiler" / "pipeline.py",
        SOURCE_ROOT / "product_compiler" / "renderer.py",
    )

    for path in paths:
        imports = _imports(path)
        assert not any(
            "planner_generator.{}".format(package) in imported
            for package in PHASE3_PACKAGES
            for imported in imports
        )


def test_phase3_packages_do_not_depend_on_legacy_market_campaign_or_active_ingestion() -> None:
    paths = tuple(
        path
        for package in PHASE3_PACKAGES
        for path in (SOURCE_ROOT / package).rglob("*.py")
        if (SOURCE_ROOT / package).exists()
    )

    for path in paths:
        imports = _imports(path)
        assert not any(
            forbidden in imported
            for forbidden in FORBIDDEN_PHASE3_IMPORTS
            for imported in imports
        ), "{} imports a forbidden Phase 3 dependency: {}".format(path, imports)


def test_configuration_cannot_select_python_renderers_or_executable_templates() -> None:
    configuration_roots = (
        ROOT / "specs" / "product_families",
        ROOT / "specs" / "content_profiles",
        ROOT / "specs" / "format_adapters",
        ROOT / "creative_profiles",
        ROOT / "templates",
    )
    prohibited = ("python_module", "callable", "eval", "script", "renderer_class")

    for root in configuration_roots:
        if not root.exists():
            continue
        for path in root.rglob("*.json"):
            content = path.read_text(encoding="utf-8").lower()
            assert not any(token in content for token in prohibited), path
