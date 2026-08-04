import pytest

from planner_generator.quality import (
    QAResult,
    QualityPolicy,
    QualityRegistry,
    RevisionDecision,
    Severity,
)


SPEC_HASH = "1" * 64
MANIFEST_HASH = "2" * 64


def policy(policy_id: str, **overrides: object) -> QualityPolicy:
    values = {
        "policy_id": policy_id,
        "severity": Severity.ADVISORY,
        "weight": 1.0,
        "requires_human_review_on_fail": False,
    }
    values.update(overrides)
    return QualityPolicy(**values)  # type: ignore[arg-type]


def evaluator_for(policy_id: str, calls: list[str], *, passed: bool = True):
    def evaluate(_subject: object) -> QAResult:
        calls.append(policy_id)
        return QAResult(
            policy_id=policy_id,
            passed=passed,
            severity=Severity.ADVISORY,
            score=1.0 if passed else 0.0,
            message="evaluated",
            requires_human_review=False,
            evidence_refs=(),
        )

    return evaluate


def test_registry_is_immutable_rejects_duplicates_and_evaluates_sorted() -> None:
    calls: list[str] = []
    empty = QualityRegistry()
    registry = empty.register(policy("z-policy"), evaluator_for("z-policy", calls)).register(
        policy("a-policy"), evaluator_for("a-policy", calls)
    )

    assert empty.policy_ids == ()
    assert registry.policy_ids == ("a-policy", "z-policy")
    with pytest.raises(ValueError, match="already registered"):
        registry.register(policy("a-policy"), evaluator_for("a-policy", calls))

    report = registry.evaluate(
        object(),
        spec_sha256=SPEC_HASH,
        artifact_manifest_sha256=MANIFEST_HASH,
    )

    assert calls == ["a-policy", "z-policy"]
    assert tuple(result.policy_id for result in report.results) == registry.policy_ids
    assert report.decision is RevisionDecision.PASS


def test_registry_applies_policy_human_review_requirement_without_mutating_result() -> None:
    raw_result = QAResult(
        policy_id="needs-review",
        passed=False,
        severity=Severity.ADVISORY,
        score=0.0,
        message="needs judgment",
        requires_human_review=False,
        evidence_refs=(),
    )
    registry = QualityRegistry().register(
        policy("needs-review", requires_human_review_on_fail=True),
        lambda _subject: raw_result,
    )

    report = registry.evaluate(
        object(),
        spec_sha256=SPEC_HASH,
        artifact_manifest_sha256=MANIFEST_HASH,
    )

    assert raw_result.requires_human_review is False
    assert report.results[0].requires_human_review is True
    assert report.decision is RevisionDecision.ESCALATE


def test_registry_rejects_results_that_do_not_match_the_registered_policy() -> None:
    registry = QualityRegistry().register(
        policy("expected"),
        lambda _subject: QAResult(
            policy_id="unrelated",
            passed=True,
            severity=Severity.ADVISORY,
            score=1.0,
            message="wrong policy",
            requires_human_review=False,
            evidence_refs=(),
        ),
    )

    with pytest.raises(ValueError, match="returned result for"):
        registry.evaluate(
            object(),
            spec_sha256=SPEC_HASH,
            artifact_manifest_sha256=MANIFEST_HASH,
        )
