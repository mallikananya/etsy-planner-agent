from dataclasses import FrozenInstanceError

import pytest

from planner_generator.quality import (
    QAResult,
    QualityPolicy,
    QualityReport,
    RevisionDecision,
    Severity,
    decide_revision,
)


SPEC_HASH = "a" * 64
MANIFEST_HASH = "b" * 64


def result(
    policy_id: str,
    *,
    passed: bool,
    severity: Severity = Severity.ADVISORY,
    score: float = 1.0,
    requires_human_review: bool = False,
) -> QAResult:
    return QAResult(
        policy_id=policy_id,
        passed=passed,
        severity=severity,
        score=score,
        message=f"{policy_id} result",
        requires_human_review=requires_human_review,
        evidence_refs=[f"evidence-{policy_id}"],
    )


def test_quality_contracts_are_frozen_and_normalize_sequences() -> None:
    qa_result = result("layout-safe", passed=True)
    policy = QualityPolicy(
        policy_id="layout-safe",
        severity=Severity.ADVISORY,
        weight=1.0,
        requires_human_review_on_fail=False,
    )

    assert qa_result.evidence_refs == ("evidence-layout-safe",)
    assert qa_result.schema_version == "1.0"
    assert policy.schema_version == "1.0"
    with pytest.raises(FrozenInstanceError):
        qa_result.score = 0.2  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        policy.weight = 2.0  # type: ignore[misc]


@pytest.mark.parametrize(
    ("results", "expected"),
    [
        ((), RevisionDecision.PASS),
        ((result("advisory", passed=False),), RevisionDecision.REVISE),
        (
            (result("review", passed=False, requires_human_review=True),),
            RevisionDecision.ESCALATE,
        ),
        (
            (
                result("review", passed=False, requires_human_review=True),
                result("hard", passed=False, severity=Severity.HARD, score=1.0),
            ),
            RevisionDecision.BLOCK,
        ),
    ],
)
def test_revision_decision_uses_deterministic_precedence(
    results: tuple[QAResult, ...], expected: RevisionDecision
) -> None:
    assert decide_revision(results) is expected
    assert decide_revision(tuple(reversed(results))) is expected


def test_hard_failure_cannot_be_offset_by_score_or_result_order() -> None:
    hard_failure = result("z-hard", passed=False, severity=Severity.HARD, score=1.0)
    high_scoring_pass = result("a-pass", passed=True, score=1.0)

    assert decide_revision((high_scoring_pass, hard_failure)) is RevisionDecision.BLOCK
    assert decide_revision((hard_failure, high_scoring_pass)) is RevisionDecision.BLOCK


def test_quality_report_sorts_results_and_rejects_an_inconsistent_decision() -> None:
    results = (
        result("z-policy", passed=True),
        result("a-policy", passed=False),
    )

    report = QualityReport.from_results(
        spec_sha256=SPEC_HASH,
        artifact_manifest_sha256=MANIFEST_HASH,
        results=results,
    )

    assert tuple(item.policy_id for item in report.results) == ("a-policy", "z-policy")
    assert report.decision is RevisionDecision.REVISE
    assert report.to_dict()["decision"] == "REVISE"
    with pytest.raises(ValueError, match="does not match"):
        QualityReport(
            spec_sha256=SPEC_HASH,
            artifact_manifest_sha256=MANIFEST_HASH,
            results=results,
            decision=RevisionDecision.PASS,
        )


def test_quality_report_rejects_duplicate_policy_results_and_bad_hashes() -> None:
    duplicate_results = (
        result("same", passed=True),
        result("same", passed=True),
    )

    with pytest.raises(ValueError, match="Duplicate QA result"):
        QualityReport.from_results(
            spec_sha256=SPEC_HASH,
            artifact_manifest_sha256=MANIFEST_HASH,
            results=duplicate_results,
        )
    with pytest.raises(ValueError, match="spec_sha256"):
        QualityReport.from_results(
            spec_sha256="not-a-digest",
            artifact_manifest_sha256=MANIFEST_HASH,
            results=(),
        )


def test_quality_contracts_round_trip_through_versioned_dictionaries() -> None:
    qa_result = QAResult.from_dict(result("round-trip", passed=True).to_dict())
    policy = QualityPolicy.from_dict(
        QualityPolicy(
            policy_id="round-trip",
            severity="advisory",  # type: ignore[arg-type]
            weight=2,
            requires_human_review_on_fail=False,
        ).to_dict()
    )
    report = QualityReport.from_results(
        spec_sha256=SPEC_HASH,
        artifact_manifest_sha256=MANIFEST_HASH,
        results=(qa_result,),
    )

    assert QAResult.from_dict(qa_result.to_dict()) == qa_result
    assert QualityPolicy.from_dict(policy.to_dict()) == policy
    assert QualityReport.from_dict(report.to_dict()) == report
