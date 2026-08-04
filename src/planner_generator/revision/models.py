from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

from planner_generator.quality.models import QAResult, RevisionDecision


@dataclass(frozen=True)
class RevisionAttempt:
    attempt: int
    campaign_id: str
    decision: RevisionDecision
    results: Tuple[QAResult, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "attempt": self.attempt,
            "campaign_id": self.campaign_id,
            "decision": self.decision.value,
            "results": [item.to_dict() for item in self.results],
        }


@dataclass(frozen=True)
class RevisionOutcome:
    decision: RevisionDecision
    selected_attempt: Optional[int]
    attempts: Tuple[RevisionAttempt, ...]
    retry_budget: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "decision": self.decision.value,
            "selected_attempt": self.selected_attempt,
            "retry_budget": self.retry_budget,
            "attempts": [item.to_dict() for item in self.attempts],
        }
