import json
from pathlib import Path

from jsonschema import Draft202012Validator

from planner_generator.quality import QualityReport


SCHEMA_PATH = Path(__file__).parents[2] / "schemas" / "quality_report.schema.json"


def test_quality_report_schema_is_json_schema_2020_12_and_encodes_precedence_values() -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))

    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["properties"]["decision"]["enum"] == [
        "PASS",
        "REVISE",
        "ESCALATE",
        "BLOCK",
    ]
    assert schema["$defs"]["qa_result"]["properties"]["severity"]["enum"] == [
        "ADVISORY",
        "HARD",
    ]
    assert "claim_evidence" in schema["required"]
    assert schema["properties"]["claim_evidence"]["items"]["$ref"] == "#/$defs/claim_evidence"

    report = QualityReport.from_results(
        spec_sha256="a" * 64,
        artifact_manifest_sha256="b" * 64,
        results=(),
    )
    Draft202012Validator(schema).validate(report.to_dict())
