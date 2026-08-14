from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[2]


def test_creative_configuration_conforms_to_schemas() -> None:
    cases = (
        (
            ROOT / "schemas" / "brand_policy.schema.json",
            (ROOT / "creative_profiles" / "atelier_aurelia.v1.brand-policy.json",),
        ),
        (
            ROOT / "schemas" / "design_profile.schema.json",
            tuple(sorted((ROOT / "creative_profiles").glob("*.v1.json"))),
        ),
    )

    for schema_path, documents in cases:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        assert documents
        for document in documents:
            validator.validate(json.loads(document.read_text(encoding="utf-8")))
