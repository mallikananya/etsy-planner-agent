from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[2]


def test_format_adapter_configuration_conforms_to_schema() -> None:
    schema = json.loads(
        (ROOT / "schemas" / "format_adapter.schema.json").read_text(encoding="utf-8")
    )
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    documents = tuple(sorted((ROOT / "specs" / "format_adapters").glob("*.json")))
    assert len(documents) == 4

    for document in documents:
        validator.validate(json.loads(document.read_text(encoding="utf-8")))
