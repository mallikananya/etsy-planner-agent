"""Phase 1 quality contract acceptance tests."""

from planner_generator.quality import (
    QAResult,
    QualityReport,
    RevisionDecision,
    Severity,
)


def test_hard_failure_is_the_non_negotiable_release_gate() -> None:
    results = (
        QAResult("visual", True, Severity.ADVISORY, 1.0, "passes"),
        QAResult("integrity", False, Severity.HARD, 1.0, "digest mismatch"),
    )

    report = QualityReport.from_results(
        spec_sha256="1" * 64,
        artifact_manifest_sha256="2" * 64,
        results=results,
    )

    assert report.decision is RevisionDecision.BLOCK
