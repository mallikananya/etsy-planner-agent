from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from planner_generator.reference_corpus import load_reference_corpus
from planner_generator.reference_corpus.registry import (
    ReferenceRegistry,
    load_reference_registry,
    validate_generated_reference_documents,
    validate_registry_matches_corpus,
)

from .test_patterns_and_documents import _registry


ROOT = Path(__file__).resolve().parents[2]


def test_reference_registry_schema_validates_hash_bound_runtime_registry() -> None:
    schema = json.loads(
        (ROOT / "schemas" / "reference_registry.schema.json").read_text(
            encoding="utf-8"
        )
    )
    Draft202012Validator.check_schema(schema)
    registry = _registry()
    Draft202012Validator(schema).validate(registry.to_dict())
    assert ReferenceRegistry.from_dict(registry.to_dict()) == registry


def test_bundled_registry_matches_source_configuration_and_generated_docs() -> None:
    corpus = load_reference_corpus(ROOT / "specs" / "references" / "sources.yaml")
    registry = load_reference_registry(
        ROOT / "specs" / "references" / "reference_registry.json"
    )

    validate_registry_matches_corpus(corpus, registry)
    validate_generated_reference_documents(registry, ROOT / "docs" / "references")
