from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Tuple

from planner_generator.quality.models import QAResult, RevisionDecision


@dataclass(frozen=True)
class VisualQualityReport:
    campaign_id: str
    results: Tuple[QAResult, ...]
    decision: RevisionDecision
    inspection_method: str = "deterministic-svg-and-text-ledger.v1"

    def __post_init__(self) -> None:
        object.__setattr__(self, "results", tuple(sorted(self.results, key=lambda item: item.policy_id)))
        object.__setattr__(self, "decision", RevisionDecision(self.decision))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": "1.0",
            "campaign_id": self.campaign_id,
            "inspection_method": self.inspection_method,
            "decision": self.decision.value,
            "results": [item.to_dict() for item in self.results],
        }
