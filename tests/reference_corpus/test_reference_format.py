"""Phase 1 reference-format acceptance tests."""

from pathlib import Path

import json
from jsonschema import Draft202012Validator

from planner_generator.reference_corpus import load_reference_corpus


ROOT = Path(__file__).parents[2]


def test_reference_format_has_unique_public_source_bindings() -> None:
    corpus = load_reference_corpus(ROOT / "specs" / "references" / "sources.yaml")

    assert len(corpus.source_ids) == len(set(corpus.source_ids))
    assert len(corpus.sources) == len({source.url for source in corpus.sources})
    assert all(source.url.startswith(("http://", "https://")) for source in corpus.sources)

    schema = json.loads((ROOT / "schemas/reference_corpus.schema.json").read_text())
    Draft202012Validator(schema).validate(corpus.to_dict())
