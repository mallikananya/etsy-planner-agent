from __future__ import annotations

import json
from pathlib import Path

import pytest

from planner_generator.cli.main import main
from planner_generator.orchestration.paths import OrchestrationRunPaths
from planner_generator.orchestration.queue import load_json_object


ROOT = Path(__file__).resolve().parents[2]


def test_orchestration_paths_are_isolated_by_product_revision_run_and_attempt(tmp_path: Path) -> None:
    first = OrchestrationRunPaths(tmp_path, "product-a", 2, "batch-a-product-a")
    second = OrchestrationRunPaths(tmp_path, "product-b", 2, "batch-a-product-b")

    assert first.run_root != second.run_root
    assert first.attempt_stage_root(1, "campaign") == (
        tmp_path.resolve()
        / "runs"
        / "product-a"
        / "revision-2"
        / "batch-a-product-a"
        / "attempts"
        / "attempt-001"
        / "campaign"
    )
    assert first.history_path.parent == first.run_root / "history"
    assert "latest" not in first.run_root.parts
    assert first.prepare_run_root() == first.run_root
    destination = first.prepare_destination(Path("qa/report.json"))
    assert destination == first.run_root / "qa" / "report.json"

    with pytest.raises(ValueError, match="explicit product run"):
        first.prepare_destination(tmp_path / "outside.json")


def test_orchestration_paths_reject_symlinks_and_traversal(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    runs = tmp_path / "runs"
    runs.mkdir()
    (runs / "product-a").symlink_to(outside, target_is_directory=True)
    paths = OrchestrationRunPaths(tmp_path, "product-a", 1, "run-one")

    with pytest.raises(ValueError, match="symlink"):
        paths.prepare_run_root()
    with pytest.raises(ValueError):
        OrchestrationRunPaths(tmp_path, "../escape", 1, "run-one")


def test_destination_rejects_internal_symlink_redirect(tmp_path: Path) -> None:
    paths = OrchestrationRunPaths(tmp_path, "product-safe", 1, "run-safe")
    paths.prepare_run_root()
    outside = tmp_path / "outside-destination"
    outside.mkdir()
    (paths.run_root / "qa").symlink_to(outside, target_is_directory=True)

    with pytest.raises(ValueError, match="symlink"):
        paths.prepare_destination(Path("qa/report.json"))


def test_closed_json_loader_rejects_intermediate_symlinks(tmp_path: Path) -> None:
    actual = tmp_path / "actual"
    actual.mkdir()
    (actual / "policy.json").write_text("{}\n", encoding="utf-8")
    (tmp_path / "linked").symlink_to(actual, target_is_directory=True)

    with pytest.raises(ValueError, match="symlink"):
        load_json_object(tmp_path / "linked" / "policy.json")


def test_phase6_static_and_generated_documents_match_closed_schemas(tmp_path: Path) -> None:
    jsonschema = pytest.importorskip("jsonschema")
    pairs = (
        (
            ROOT / "specs" / "orchestration" / "daily_policy.json",
            ROOT / "schemas" / "orchestration_policy.schema.json",
        ),
        (
            ROOT / "tests" / "fixtures" / "orchestration" / "opportunities.json",
            ROOT / "schemas" / "opportunity_queue.schema.json",
        ),
    )
    for document_path, schema_path in pairs:
        jsonschema.validate(
            json.loads(document_path.read_text(encoding="utf-8")),
            json.loads(schema_path.read_text(encoding="utf-8")),
        )

    main(
        [
            "run-orchestration-batch",
            "--policy",
            str(pairs[0][0]),
            "--opportunities",
            str(pairs[1][0]),
            "--output",
            str(tmp_path),
            "--batch-id",
            "schema-batch",
        ]
    )
    batch_root = tmp_path / "batches" / "schema-batch"
    job_history = next((tmp_path / "runs").glob("*/revision-1/*/history/job-history.json"))
    generated = (
        (job_history, ROOT / "schemas" / "product_job_history.schema.json"),
        (
            batch_root / "review" / "final-review-inbox.json",
            ROOT / "schemas" / "release_review_inbox.schema.json",
        ),
        (
            batch_root / "observability" / "metrics.json",
            ROOT / "schemas" / "operational_metrics.schema.json",
        ),
    )
    for document_path, schema_path in generated:
        jsonschema.validate(
            json.loads(document_path.read_text(encoding="utf-8")),
            json.loads(schema_path.read_text(encoding="utf-8")),
        )
