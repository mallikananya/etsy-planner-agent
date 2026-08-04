from __future__ import annotations

import json
from pathlib import Path

import pytest

from planner_generator.content_profiles.registry import (
    ContentProfileRegistry,
    load_content_profile_registry,
)
from planner_generator.content_profiles.resolution import resolve_content_profile
from planner_generator.product_families.registry import load_product_family_registry


REPO_ROOT = Path(__file__).resolve().parents[2]


def _registries():
    families = load_product_family_registry(REPO_ROOT / "specs" / "product_families")
    profiles = load_content_profile_registry(REPO_ROOT / "specs" / "content_profiles")
    return families, profiles


def test_shipped_profiles_cover_three_representative_niches_deterministically():
    _, profiles = _registries()

    assert profiles.niche_ids == (
        "home_management",
        "small_business_branding",
        "student_planning",
    )
    assert ContentProfileRegistry(tuple(reversed(profiles.profiles))).niche_ids == profiles.niche_ids


def test_resolution_enforces_compatibility_and_required_roles():
    families, profiles = _registries()
    resolved = resolve_content_profile(
        families.require("dated_navigable_planner"),
        profiles.require("student_planning"),
    )

    assert resolved.family_id == "dated_navigable_planner"
    assert resolved.niche_id == "student_planning"
    assert resolved.required_page_roles == (
        "cover",
        "index",
        "monthly_calendar",
        "weekly_schedule",
        "academic_year_overview",
        "semester_overview",
        "assignment_tracker",
    )
    assert "guarantees_higher_grades" in resolved.unsupported_claims


def test_incompatible_family_and_unsupported_role_fail_before_selection():
    families, profiles = _registries()
    student = profiles.require("student_planning")

    with pytest.raises(ValueError, match="not compatible"):
        resolve_content_profile(families.require("guided_workbook"), student)

    altered = student.__class__(
        **{
            **{field: getattr(student, field) for field in student.__dataclass_fields__},
            "required_page_roles": (*student.required_page_roles, "medical_diagnosis"),
        }
    )
    with pytest.raises(ValueError, match="does not support required niche page role"):
        resolve_content_profile(families.require("dated_navigable_planner"), altered)


def test_all_shipped_profiles_resolve_against_declared_families():
    families, profiles = _registries()

    for profile in profiles.profiles:
        for family_id in profile.compatible_product_families:
            result = resolve_content_profile(families.require(family_id), profile)
            assert set(profile.required_page_roles) <= set(result.required_page_roles)


def test_content_loader_rejects_non_object_and_unknown_profile(tmp_path):
    (tmp_path / "bad.json").write_text("[]", encoding="utf-8")
    with pytest.raises(TypeError, match="JSON object"):
        load_content_profile_registry(tmp_path)

    _, profiles = _registries()
    with pytest.raises(KeyError, match="Unknown content profile"):
        profiles.require("missing")


def test_content_profile_files_match_schema():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads(
        (REPO_ROOT / "schemas" / "content_profile.schema.json").read_text(encoding="utf-8")
    )
    for path in sorted((REPO_ROOT / "specs" / "content_profiles").glob("*.json")):
        jsonschema.Draft202012Validator(schema).validate(
            json.loads(path.read_text(encoding="utf-8"))
        )
