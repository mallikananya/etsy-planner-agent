from __future__ import annotations

from pathlib import Path
import json

import pytest
from jsonschema import Draft202012Validator

from planner_generator.content_profiles.registry import load_content_profile_registry
from planner_generator.reference_corpus.pattern_index import load_reference_pattern_index
from planner_generator.reference_corpus.registry import load_reference_registry
from planner_generator.templates.registry import load_template_registry


ROOT = Path(__file__).resolve().parents[2]


def test_reference_pattern_index_is_hash_bound_and_covers_phase3_configuration() -> None:
    registry = load_reference_registry(
        ROOT / "specs" / "references" / "reference_registry.json"
    )
    index = load_reference_pattern_index(
        ROOT / "specs" / "references" / "pattern_index.json", registry
    )
    contents = load_content_profile_registry(ROOT / "specs" / "content_profiles")
    templates = load_template_registry(ROOT / "templates")

    configured = {
        pattern
        for profile in contents.profiles
        for pattern in profile.reference_patterns
    }.union(
        pattern
        for template in templates.templates
        for pattern in template.validated_reference_patterns
    )
    assert configured.issubset(index.pattern_ids)
    assert index.reference_registry_sha256 == registry.sha256
    assert all(set(pattern.source_ids).issubset(registry.source_ids) for pattern in index.patterns)
    schema = json.loads(
        (ROOT / "schemas" / "reference_pattern_index.schema.json").read_text(
            encoding="utf-8"
        )
    )
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(index.to_dict())


def test_pattern_index_rejects_stale_registry_digest(tmp_path: Path) -> None:
    registry = load_reference_registry(
        ROOT / "specs" / "references" / "reference_registry.json"
    )
    source = ROOT / "specs" / "references" / "pattern_index.json"
    changed = source.read_text(encoding="utf-8").replace(registry.sha256, "0" * 64)
    path = tmp_path / "pattern-index.json"
    path.write_text(changed, encoding="utf-8")

    with pytest.raises(ValueError, match="digest|stale"):
        load_reference_pattern_index(path, registry)
