from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src" / "planner_generator"
PRODUCTION_ROOTS = (SOURCE / "release", SOURCE / "publishing" / "etsy")
FORBIDDEN_IMPORTS = (
    "planner_generator.bundle_builder",
    "planner_generator.copywriting_engine",
    "planner_generator.etsy_listing_asset_generator",
    "planner_generator.etsy_publisher",
    "planner_generator.exports",
    "planner_generator.listing_assets",
    "planner_generator.market_intelligence",
    "planner_generator.preview_mockup_renderer",
    "planner_generator.product_generation",
    "planner_generator.product_generator",
    "planner_generator.seo",
)
REMOVED_PATHS = (
    "bundle_builder",
    "copywriting_engine",
    "etsy_listing_asset_generator",
    "etsy_publisher",
    "exports/bundle_exporter.py",
    "listing_assets",
    "preview_mockup_renderer",
    "product_generation/pipeline.py",
    "product_generator/pipeline.py",
    "product_generator/design_system.py",
)


def _imports(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            yield node.module


def test_phase7_release_path_has_no_legacy_market_or_seo_dependencies() -> None:
    violations = []
    for root in PRODUCTION_ROOTS:
        for path in root.rglob("*.py"):
            for imported in _imports(path):
                if imported.startswith(FORBIDDEN_IMPORTS):
                    violations.append("{} imports {}".format(path.relative_to(ROOT), imported))
    assert violations == []


def test_legacy_generation_and_payload_publishing_paths_are_removed() -> None:
    remaining = [path for path in REMOVED_PATHS if (SOURCE / path).exists()]
    assert remaining == []
    assert not (SOURCE / "etsy_integration" / "submission.py").exists()
    assert not (SOURCE / "etsy_integration" / "preflight.py").exists()
    assert not (SOURCE / "etsy_integration" / "review.py").exists()


def test_release_code_never_discovers_latest_or_fallback_artifacts() -> None:
    violations = []
    forbidden_fragments = ('glob("*', "rglob(", '"latest"', "'latest'", "fallback product", "first product")
    for root in PRODUCTION_ROOTS:
        for path in root.rglob("*.py"):
            text = path.read_text(encoding="utf-8").lower()
            if any(fragment in text for fragment in forbidden_fragments):
                violations.append(str(path.relative_to(ROOT)))
    assert violations == []


def test_public_cli_has_no_arbitrary_payload_or_legacy_generation_commands() -> None:
    cli_text = (SOURCE / "cli" / "main.py").read_text(encoding="utf-8")
    forbidden_commands = (
        "submit-etsy-draft",
        "generate-listing-assets",
        "render-previews",
        "build-bundle",
        "generate-product",
    )
    assert [command for command in forbidden_commands if command in cli_text] == []
