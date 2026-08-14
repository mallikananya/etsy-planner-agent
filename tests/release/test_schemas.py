from __future__ import annotations

from pathlib import Path

import jsonschema

from planner_generator.release.models import ReleaseCandidate

from .helpers import release_fixture


ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = (
    "release_candidate.schema.json",
    "etsy_preflight_report.schema.json",
    "etsy_operation_journal.schema.json",
    "etsy_draft_receipt.schema.json",
    "etsy_remote_verification.schema.json",
    "etsy_approval_record.schema.json",
    "etsy_publication_receipt.schema.json",
    "etsy_capability_snapshot.schema.json",
)


def test_phase7_schemas_are_valid_and_release_fixture_conforms(tmp_path) -> None:
    loaded = {}
    for name in SCHEMAS:
        schema = __import__("json").loads((ROOT / "schemas" / name).read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        loaded[name] = schema

    payload, _ = release_fixture(tmp_path)
    candidate = ReleaseCandidate.from_dict(payload)
    jsonschema.validate(candidate.to_dict(), loaded["release_candidate.schema.json"])
