from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src/planner_generator"
FORBIDDEN_SEGMENTS = {
    "seo",
    "market_intelligence",
    "copywriting_engine",
    "listing_assets",
    "etsy_listing_asset_generator",
    "etsy_publisher",
    "preview_mockup_renderer",
    "review_showroom",
}


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
    return imports


def test_compiler_and_canonical_renderer_do_not_import_campaign_or_market_packages():
    paths = [
        *sorted((SRC / "product_compiler").glob("*.py")),
        SRC / "rendering/page_renderer.py",
        SRC / "rendering/pdf_to_png.py",
        SRC / "rendering/html_to_png.py",
    ]

    violations = []
    for path in paths:
        for imported in _imports(path):
            segments = set(imported.split("."))
            if segments & FORBIDDEN_SEGMENTS:
                violations.append(f"{path.relative_to(ROOT)} imports {imported}")

    assert violations == []


def test_product_compiler_has_exactly_one_public_entrypoint():
    import planner_generator.product_compiler as product_compiler

    assert product_compiler.__all__ == ("compile_product",)


def test_exactly_one_canonical_render_coordinator_is_defined():
    matches = []
    for path in SRC.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        matches.extend(
            (path, node.lineno)
            for node in ast.walk(tree)
            if isinstance(node, ast.ClassDef) and node.name == "CanonicalRenderCoordinator"
        )

    assert len(matches) == 1


def test_canonical_path_has_no_soft_life_inventory_dependency():
    active_paths = [
        *sorted((SRC / "product_compiler").glob("*.py")),
        SRC / "workflow/context.py",
        SRC / "rendering/page_renderer.py",
    ]
    source = "\n".join(path.read_text(encoding="utf-8") for path in active_paths)

    assert "build_soft_life_inventory" not in source
    assert "product_generator.inventory" not in source
    assert "soft_life_wellness_planner" not in source


def test_public_cli_has_no_legacy_generation_commands():
    source = (SRC / "cli/main.py").read_text(encoding="utf-8")

    assert '"validate-product-spec"' in source
    assert '"render-foundation-fixture"' in source
    for legacy_command in (
        "build-page",
        "build-bundle",
        "build-all",
        "build-bundle-variations",
        "generate-listing-assets",
        "prepare-etsy-draft",
        "submit-etsy-draft",
    ):
        assert f'"{legacy_command}"' not in source
