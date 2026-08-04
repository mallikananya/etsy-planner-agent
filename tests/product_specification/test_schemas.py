from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from planner_generator.artifacts import AssetRecord


ROOT = Path(__file__).resolve().parents[2]
SCHEMA_URI = "https://json-schema.org/draft/2020-12/schema"


def test_product_specification_schema_uses_draft_2020_12() -> None:
    schema = json.loads((ROOT / "schemas" / "product_specification.schema.json").read_text())

    assert schema["$schema"] == SCHEMA_URI
    assert schema["properties"]["schema_version"]["const"] == "1.0.0"
    assert set(schema["required"]) >= {
        "schema_version",
        "revision",
        "purpose",
        "identity",
        "declared_page_count",
        "formats",
        "inventory",
    }
    asset_path = schema["$defs"]["assetInput"]["properties"]["path"]
    assert "not" in asset_path
    assert r"\.\." in asset_path["not"]["pattern"]
    assert schema["properties"]["declared_page_count"]["maximum"] == 200
    assert schema["properties"]["formats"]["maxItems"] == 4
    assert schema["properties"]["navigation"]["maxItems"] == 1000

    fixture = json.loads(
        (ROOT / "tests/fixtures/product_specs/minimal_multiformat.json").read_text()
    )
    Draft202012Validator(schema).validate(fixture)

    over_limit = json.loads(json.dumps(fixture))
    for index in range(3, 6):
        over_limit["formats"].append(
            {
                "format_id": "format-{}".format(index),
                "media_type": "application/pdf",
                "page_size_id": "letter",
            }
        )
    assert list(Draft202012Validator(schema).iter_errors(over_limit))


def test_asset_record_schema_uses_draft_2020_12_and_exact_hash_shape() -> None:
    schema = json.loads((ROOT / "schemas" / "asset_record.schema.json").read_text())

    assert schema["$schema"] == SCHEMA_URI
    assert schema["properties"]["sha256"]["pattern"] == "^[0-9a-f]{64}$"
    assert schema["$defs"]["provenance"]["properties"]["source_sha256"]["pattern"] == "^[0-9a-f]{64}$"

    record = AssetRecord(
        asset_id="canonical-pdf",
        kind="canonical_pdf",
        media_type="application/pdf",
        relative_path="canonical/pdf/a4/product.pdf",
        size_bytes=1,
        sha256="a" * 64,
        product_id="product",
        revision="r1",
        run_id="run-1",
        license="generated",
    )
    Draft202012Validator(schema).validate(record.to_dict())
