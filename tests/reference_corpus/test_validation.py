import json
from pathlib import Path

import pytest

from planner_generator.reference_corpus import (
    ReferenceValidationError,
    load_reference_corpus,
    validate_reference_documentation,
    validate_reference_matrix,
)


ROOT = Path(__file__).parents[2]
SOURCES_PATH = ROOT / "specs" / "references" / "sources.yaml"
DOCS_PATH = ROOT / "docs" / "references"
SCHEMA_PATH = ROOT / "schemas" / "reference_corpus.schema.json"


def test_reference_schema_uses_json_schema_2020_12() -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))

    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["properties"]["sources"]["items"]["$ref"] == "#/$defs/source"
    assert schema["$defs"]["source"]["properties"]["url"]["pattern"] == "^https?://"


def test_bundled_reference_docs_are_nonempty_and_matrix_ids_are_known() -> None:
    corpus = load_reference_corpus(SOURCES_PATH)

    validate_reference_documentation(corpus, DOCS_PATH)


def test_reference_matrix_rejects_unknown_source_ids(tmp_path: Path) -> None:
    corpus = load_reference_corpus(SOURCES_PATH)
    matrix = tmp_path / "reference_matrix.md"
    matrix.write_text("| Capability | Evidence |\n| --- | --- |\n| tabs | [ref:not-known] |\n")

    with pytest.raises(ReferenceValidationError, match="not-known"):
        validate_reference_matrix(corpus, matrix)


def test_reference_documentation_rejects_empty_required_doc(tmp_path: Path) -> None:
    corpus = load_reference_corpus(SOURCES_PATH)
    for name in (
        "reference_corpus.md",
        "reference_matrix.md",
        "commercial_patterns.md",
        "atelier_aurelia_quality_standard.md",
    ):
        (tmp_path / name).write_text("placeholder", encoding="utf-8")
    (tmp_path / "commercial_patterns.md").write_text("   \n", encoding="utf-8")

    with pytest.raises(ReferenceValidationError, match="commercial_patterns.md"):
        validate_reference_documentation(corpus, tmp_path)


def test_reference_matrix_requires_explicit_source_citations(tmp_path: Path) -> None:
    corpus = load_reference_corpus(SOURCES_PATH)
    matrix = tmp_path / "reference_matrix.md"
    matrix.write_text("# Matrix\n\nNo explicit source citations yet.\n", encoding="utf-8")

    with pytest.raises(ReferenceValidationError, match="at least one"):
        validate_reference_matrix(corpus, matrix)
