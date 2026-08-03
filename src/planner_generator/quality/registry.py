"""Deterministic quality-policy registration and evaluation."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Callable, ClassVar, Sequence, Tuple

from .models import QAResult, QualityPolicy, QualityReport


QualityEvaluator = Callable[[Any], QAResult]


@dataclass(frozen=True)
class _RegistryEntry:
    policy: QualityPolicy
    evaluator: QualityEvaluator


@dataclass(frozen=True)
class QualityRegistry:
    """An immutable registry whose evaluation order is always ``policy_id`` order."""

    _entries: Sequence[_RegistryEntry] = ()

    EMPTY: ClassVar["QualityRegistry"]

    def __post_init__(self) -> None:
        sorted_entries = tuple(sorted(self._entries, key=lambda item: item.policy.policy_id))
        policy_ids = tuple(entry.policy.policy_id for entry in sorted_entries)
        if len(set(policy_ids)) != len(policy_ids):
            duplicates = sorted(
                policy_id for policy_id in set(policy_ids) if policy_ids.count(policy_id) > 1
            )
            raise ValueError(f"Quality policies already registered: {', '.join(duplicates)}")
        object.__setattr__(self, "_entries", sorted_entries)

    @property
    def policies(self) -> Tuple[QualityPolicy, ...]:
        return tuple(entry.policy for entry in self._entries)

    @property
    def policy_ids(self) -> Tuple[str, ...]:
        return tuple(policy.policy_id for policy in self.policies)

    def register(
        self, policy: QualityPolicy, evaluator: QualityEvaluator
    ) -> "QualityRegistry":
        """Return a new registry containing ``policy`` and its evaluator."""

        if policy.policy_id in self.policy_ids:
            raise ValueError(f"Quality policy '{policy.policy_id}' is already registered")
        if not callable(evaluator):
            raise ValueError("evaluator must be callable")
        return QualityRegistry((*self._entries, _RegistryEntry(policy, evaluator)))

    def evaluate(
        self,
        subject: Any,
        *,
        spec_sha256: str,
        artifact_manifest_sha256: str,
    ) -> QualityReport:
        """Evaluate all policies in stable order and return a derived report."""

        results = tuple(self._evaluate_entry(entry, subject) for entry in self._entries)
        return QualityReport.from_results(
            spec_sha256=spec_sha256,
            artifact_manifest_sha256=artifact_manifest_sha256,
            results=results,
        )

    @staticmethod
    def _evaluate_entry(entry: _RegistryEntry, subject: Any) -> QAResult:
        result = entry.evaluator(subject)
        if not isinstance(result, QAResult):
            raise ValueError(
                f"Quality evaluator for '{entry.policy.policy_id}' must return QAResult"
            )
        if result.policy_id != entry.policy.policy_id:
            raise ValueError(
                f"Quality policy '{entry.policy.policy_id}' returned result for "
                f"'{result.policy_id}'"
            )
        if result.severity is not entry.policy.severity:
            raise ValueError(
                f"Quality result severity for '{result.policy_id}' does not match its policy"
            )
        requires_review = result.requires_human_review or (
            not result.passed and entry.policy.requires_human_review_on_fail
        )
        if requires_review == result.requires_human_review:
            return result
        return replace(result, requires_human_review=requires_review)


# A descriptive alias for callers that prefer the longer domain name.
QualityPolicyRegistry = QualityRegistry
QualityRegistry.EMPTY = QualityRegistry()
