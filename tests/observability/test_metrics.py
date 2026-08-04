from __future__ import annotations

import dataclasses
import json
from pathlib import Path

from planner_generator.observability.events import project_events
from planner_generator.observability.metrics import build_operational_metrics
from planner_generator.observability.reports import write_json_report
from planner_generator.orchestration.lifecycle import transition_job
from planner_generator.orchestration.models import FailureCode, JobState

from tests.orchestration.test_lifecycle_and_revision import _job


def test_operational_metrics_are_derived_without_sensitive_payloads() -> None:
    template_failed = transition_job(
        dataclasses.replace(
            _job(JobState.COMPILING, attempts=1),
            job_id="job-two",
            candidate_id="candidate-two",
            product_id="product-two",
        ),
        JobState.BLOCKED,
        timestamp="2026-08-03T12:00:00Z",
        failure_code=FailureCode.PRINT_MARGIN_FAILURE,
        subsystem_version="metrics-test.v1",
    )
    jobs = (
        _job(JobState.READY_FOR_FINAL_REVIEW, attempts=2),
        template_failed,
        dataclasses.replace(
            _job(JobState.NEEDS_OPERATOR_REVIEW, attempts=3),
            job_id="job-three",
            candidate_id="candidate-three",
            product_id="product-three",
        ),
    )
    report = build_operational_metrics(
        jobs,
        evaluated_count=5,
        selected_count=3,
        template_ids=("template-a", "template-a", "template-b"),
        asset_ids=("asset-a", "asset-a", "asset-b"),
        estimated_generation_cost_micros=3000,
        opportunity_rejected_count=2,
        template_ids_by_product={
            "product-one": ("template-a",),
            "product-two": ("template-a",),
            "product-three": ("template-b",),
        },
        product_family_by_product={
            "product-one": "planner",
            "product-two": "planner",
            "product-three": "workbook",
        },
        qa_score_by_product={
            "product-one": 9000,
            "product-two": 7000,
            "product-three": 8000,
        },
    )
    payload = report.to_dict()

    assert payload["jobs_evaluated"] == 5
    assert payload["jobs_selected"] == 3
    assert payload["jobs_completed"] == 1
    assert payload["jobs_blocked"] == 1
    assert payload["jobs_escalated"] == 1
    assert payload["jobs_automatically_revised"] == 2
    assert payload["opportunities_rejected"] == 2
    assert payload["average_attempts_millis"] == 2000
    assert payload["average_processing_time_millis"] == 0
    assert payload["template_selection_frequency"] == {"template-a": 2, "template-b": 1}
    assert payload["failure_rate_by_template_basis_points"] == {
        "template-a": 5000,
        "template-b": 0,
    }
    assert payload["qa_scores_by_product_family_basis_points"] == {
        "planner": 8000,
        "workbook": 8000,
    }
    assert payload["asset_reuse"] == {"asset-a": 2, "asset-b": 1}
    assert "target_buyer" not in payload


def test_operational_events_and_reports_use_bounded_transition_fields(tmp_path: Path) -> None:
    job = transition_job(
        _job(),
        JobState.SPECIFYING,
        timestamp="2026-08-03T12:00:00Z",
        subsystem_version="metrics-test.v1",
    )
    events = project_events((job,))
    path = write_json_report(tmp_path / "events.json", {"events": [item.to_dict() for item in events]})
    payload = json.loads(path.read_text(encoding="utf-8"))

    assert payload["events"][0]["job_id"] == "job-one"
    assert payload["events"][0]["next_state"] == "SPECIFYING"
    assert set(payload["events"][0]) == {
        "job_id",
        "transition_id",
        "previous_state",
        "next_state",
        "failure_code",
    }
