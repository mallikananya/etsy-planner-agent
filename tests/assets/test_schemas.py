from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from planner_generator.assets.registry import AssetRegistry

from .helpers import approved_code_record


ROOT = Path(__file__).resolve().parents[2]


def test_asset_candidate_and_registry_schemas_validate_runtime_contracts() -> None:
    candidate_schema = json.loads(
        (ROOT / "schemas" / "asset_candidate.schema.json").read_text(
            encoding="utf-8"
        )
    )
    registry_schema = json.loads(
        (ROOT / "schemas" / "asset_registry.schema.json").read_text(
            encoding="utf-8"
        )
    )
    Draft202012Validator.check_schema(candidate_schema)
    Draft202012Validator.check_schema(registry_schema)

    record = approved_code_record()
    Draft202012Validator(candidate_schema).validate(record.to_dict())
    Draft202012Validator(registry_schema).validate(
        AssetRegistry((record,)).to_dict()
    )


def test_asset_registry_schema_rejects_legacy_records_key() -> None:
    schema = json.loads(
        (ROOT / "schemas" / "asset_registry.schema.json").read_text(
            encoding="utf-8"
        )
    )
    errors = list(
        Draft202012Validator(schema).iter_errors(
            {"schema_version": "1.0", "records": []}
        )
    )
    assert errors
