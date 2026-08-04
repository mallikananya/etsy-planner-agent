from __future__ import annotations

import json
from pathlib import Path

import pytest

from planner_generator.templates.models import TemplateManifest, TemplateMaturity
from planner_generator.templates.registry import TemplateRegistry, load_template_registry

from .helpers import template_manifest


ROOT = Path(__file__).resolve().parents[2]


def _write_registry(root: Path, manifests: list[TemplateManifest]) -> None:
    (root / "manifests").mkdir(parents=True)
    (root / "page_families").mkdir(parents=True)
    paths = []
    for index, manifest in enumerate(manifests):
        relative = "page_families/manifest-{}.json".format(index)
        (root / relative).write_text(json.dumps(manifest.to_dict()), encoding="utf-8")
        paths.append(relative)
    (root / "manifests" / "registry.json").write_text(
        json.dumps({"schema_version": "1.0", "manifests": paths}),
        encoding="utf-8",
    )


def test_repository_registry_loads_deterministically_with_real_structural_variants() -> None:
    registry = load_template_registry(ROOT / "templates")
    assert TemplateRegistry.from_directory(ROOT / "templates") == registry

    assert len(registry.templates) >= 15
    assert registry.template_ids == tuple(sorted(registry.template_ids))
    assert {
        "dated_navigable_planner",
        "guided_workbook",
        "tracker_and_log",
    }.issubset(
        {
            family
            for manifest in registry.templates
            for family in manifest.supported_product_families
        }
    )
    region_graphs = {
        tuple(region.semantic_role for region in manifest.layout_regions)
        for manifest in registry.production_templates
    }
    assert len(region_graphs) >= 8
    weekly_candidates = tuple(
        manifest
        for manifest in registry.production_templates
        if manifest.page_role == "weekly_schedule"
        and "student_planning" in manifest.supported_niches
    )
    assert len(weekly_candidates) >= 2
    assert len({item.composition_variant for item in weekly_candidates}) >= 2


def test_registry_is_immutable_sorted_and_rejects_duplicate_ids() -> None:
    first = template_manifest("z-weekly.v1")
    second = template_manifest("a-weekly.v1")

    registry = TemplateRegistry((first, second))

    assert registry.template_ids == ("a-weekly.v1", "z-weekly.v1")
    assert registry.sha256 == TemplateRegistry((second, first)).sha256
    assert registry.register(template_manifest("new-weekly.v1")).require(
        "new-weekly.v1"
    ).template_id == "new-weekly.v1"
    assert "new-weekly.v1" not in registry.template_ids
    with pytest.raises(ValueError, match="Duplicate template_id"):
        TemplateRegistry((first, first))


def test_registry_loader_rejects_traversal_symlinks_and_oversized_files(tmp_path: Path) -> None:
    root = tmp_path / "templates"
    _write_registry(root, [template_manifest()])
    index = root / "manifests" / "registry.json"
    index.write_text(
        json.dumps({"schema_version": "1.0", "manifests": ["../escape.json"]}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="page_families"):
        load_template_registry(root)

    _write_registry(tmp_path / "other", [template_manifest()])
    source = tmp_path / "other" / "page_families" / "manifest-0.json"
    symlink_root = tmp_path / "symlink-templates"
    (symlink_root / "manifests").mkdir(parents=True)
    (symlink_root / "page_families").mkdir()
    (symlink_root / "page_families" / "manifest.json").symlink_to(source)
    (symlink_root / "manifests" / "registry.json").write_text(
        json.dumps(
            {"schema_version": "1.0", "manifests": ["page_families/manifest.json"]}
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="symlink"):
        load_template_registry(symlink_root)


def test_registry_filters_production_templates() -> None:
    registry = TemplateRegistry(
        (
            template_manifest("production.v1"),
            template_manifest(
                "experimental.v1", maturity=TemplateMaturity.EXPERIMENTAL
            ),
            template_manifest("deprecated.v1", maturity=TemplateMaturity.DEPRECATED),
        )
    )

    assert tuple(item.template_id for item in registry.production_templates) == (
        "production.v1",
    )


def test_registry_loader_rejects_duplicate_json_keys(tmp_path: Path) -> None:
    root = tmp_path / "templates"
    _write_registry(root, [template_manifest()])
    manifest_path = root / "page_families" / "manifest-0.json"
    text = manifest_path.read_text(encoding="utf-8")
    manifest_path.write_text(
        text.replace(
            '"template_id": "weekly_academic_schedule.v1"',
            '"template_id": "shadow.v1", "template_id": "weekly_academic_schedule.v1"',
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Duplicate JSON key 'template_id'"):
        load_template_registry(root)
