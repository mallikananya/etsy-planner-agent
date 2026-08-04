from __future__ import annotations

import json
from pathlib import Path

from planner_generator.cli.main import main


ROOT = Path(__file__).resolve().parents[2]
POLICY = ROOT / "specs" / "orchestration" / "daily_policy.json"
OPPORTUNITIES = ROOT / "tests" / "fixtures" / "orchestration" / "opportunities.json"


def test_phase6_validates_policy_and_runs_truthful_fixture_batch(tmp_path: Path, capsys) -> None:
    main(
        [
            "validate-orchestration-config",
            "--policy",
            str(POLICY),
            "--opportunities",
            str(OPPORTUNITIES),
        ]
    )
    assert "3 opportunities" in capsys.readouterr().out

    main(
        [
            "run-orchestration-batch",
            "--policy",
            str(POLICY),
            "--opportunities",
            str(OPPORTUNITIES),
            "--output",
            str(tmp_path),
            "--batch-id",
            "phase6-smoke",
        ]
    )
    output = capsys.readouterr().out
    assert "2 selected" in output
    assert "2 genuine escalation" in output
    assert "no product, customer ZIP, Etsy draft, or live listing" in output

    batch_path = tmp_path / "batches" / "phase6-smoke" / "batch-manifest.json"
    inbox_path = tmp_path / "batches" / "phase6-smoke" / "review" / "final-review-inbox.json"
    metrics_path = tmp_path / "batches" / "phase6-smoke" / "observability" / "metrics.json"
    batch = json.loads(batch_path.read_text(encoding="utf-8"))
    inbox = json.loads(inbox_path.read_text(encoding="utf-8"))
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))

    assert batch["publication_performed"] is False
    assert {item["state"] for item in batch["jobs"]} == {"NEEDS_OPERATOR_REVIEW"}
    assert len(inbox["items"]) == 2
    assert all(item["package_kind"] == "fixture_escalation" for item in inbox["items"])
    assert metrics["jobs_escalated"] == 2
    assert not tuple(tmp_path.rglob("*.zip"))
    assert not tuple(tmp_path.rglob("*.pdf"))
    assert not tuple(tmp_path.rglob("*etsy*draft*"))

    history_path = next((tmp_path / "runs").glob("*/revision-1/*/history/job-history.json"))
    product_run_root = history_path.parents[1]
    package_path = product_run_root / "review" / "release-review-package.json"
    main(
        [
            "record-final-review-decision",
            "--history",
            str(history_path),
            "--package",
            str(package_path),
            "--decision",
            "request-revision",
            "--reason",
            "supply the missing Phase 4 verified product",
            "--output",
            str(tmp_path),
            "--timestamp",
            "2026-08-03T14:00:00Z",
        ]
    )
    assert "REVISION_REQUESTED" in capsys.readouterr().out
    updated_history = json.loads(history_path.read_text(encoding="utf-8"))
    assert updated_history["state"] == "REVISION_REQUESTED"
    revision_histories = tuple(
        (tmp_path / "runs" / updated_history["product_id"]).glob(
            "revision-2/*/history/job-history.json"
        )
    )
    assert revision_histories

    main(
        [
            "run-orchestration-revision",
            "--policy",
            str(POLICY),
            "--opportunities",
            str(OPPORTUNITIES),
            "--history",
            str(revision_histories[0]),
            "--parent-history",
            str(history_path),
            "--output",
            str(tmp_path),
        ]
    )
    assert "NEEDS_OPERATOR_REVIEW" in capsys.readouterr().out
