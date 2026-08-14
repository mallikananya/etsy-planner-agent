from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from planner_generator.product_design.samples import render_candidate_samples
from planner_generator.product_design.selection import resolve_product_design

from .helpers import FAMILY_CASES, ROOT, build_specification
from .test_selection import ASSET_ROOT, _registries


def test_phase3_output_schemas_validate_plan_report_and_sample_manifest(
    tmp_path: Path,
) -> None:
    resolution = resolve_product_design(
        build_specification(*FAMILY_CASES[0]),
        sample_evaluator=lambda candidate: render_candidate_samples(
            candidate, tmp_path, asset_root=ASSET_ROOT
        ),
        **_registries(),
    )
    selected_root = tmp_path / resolution.plan.candidate_id
    subjects = (
        ("resolved_design_plan.schema.json", resolution.plan.to_dict()),
        (
            "design_compatibility_report.schema.json",
            resolution.compatibility_report.to_dict(),
        ),
        ("design_selection_report.schema.json", resolution.report.to_dict()),
        (
            "design_sample_manifest.schema.json",
            json.loads((selected_root / "sample-manifest.json").read_text(encoding="utf-8")),
        ),
    )

    for schema_name, payload in subjects:
        schema = json.loads((ROOT / "schemas" / schema_name).read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(payload)
