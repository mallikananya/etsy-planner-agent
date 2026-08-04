from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from planner_generator.product_families.registry import (
    ProductFamilyRegistry,
    load_product_family_registry,
)
from planner_generator.product_families.validation import validate_product_family_registry


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_shipped_registry_contains_three_structurally_different_families():
    registry = load_product_family_registry(REPO_ROOT / "specs" / "product_families")

    assert registry.family_ids == (
        "dated_navigable_planner",
        "guided_workbook",
        "tracker_and_log",
    )
    validate_product_family_registry(registry)
    assert registry.require("dated_navigable_planner").navigation_expectation.value == "required"
    assert registry.require("guided_workbook").date_hierarchy == ()
    assert "checklist" in registry.require("tracker_and_log").required_page_roles


def test_registry_orders_records_and_rejects_duplicates():
    loaded = load_product_family_registry(REPO_ROOT / "specs" / "product_families")
    reversed_registry = ProductFamilyRegistry(tuple(reversed(loaded.families)))

    assert reversed_registry.family_ids == loaded.family_ids
    with pytest.raises(ValueError, match="Duplicate family_id"):
        ProductFamilyRegistry((loaded.families[0], loaded.families[0]))
    with pytest.raises(KeyError, match="Unknown product family"):
        loaded.require("not_registered")


def test_loader_rejects_duplicate_json_keys_and_unbounded_files(tmp_path, monkeypatch):
    duplicate = tmp_path / "duplicate.json"
    duplicate.write_text('{"family_id":"a","family_id":"b"}', encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        load_product_family_registry(tmp_path)

    duplicate.unlink()
    oversized = tmp_path / "large.json"
    oversized.write_text("{}", encoding="utf-8")
    monkeypatch.setattr("planner_generator.product_families.registry.MAX_CONFIG_FILE_BYTES", 1)
    with pytest.raises(ValueError, match="size limit"):
        load_product_family_registry(tmp_path)


def test_validation_rejects_formatless_family():
    loaded = load_product_family_registry(REPO_ROOT / "specs" / "product_families")

    with pytest.raises(ValueError, match="supported format"):
        replace(loaded.families[0], supported_format_ids=())


def test_product_family_files_match_schema():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads(
        (REPO_ROOT / "schemas" / "product_family.schema.json").read_text(encoding="utf-8")
    )
    for path in sorted((REPO_ROOT / "specs" / "product_families").glob("*.json")):
        jsonschema.Draft202012Validator(schema).validate(
            json.loads(path.read_text(encoding="utf-8"))
        )
