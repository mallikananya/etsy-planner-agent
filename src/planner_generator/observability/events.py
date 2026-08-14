"""Bounded event projections from immutable job transitions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, Tuple

from planner_generator.orchestration.models import JobTransition, ProductJob


@dataclass(frozen=True)
class OperationalEvent:
    job_id: str
    transition_id: str
    previous_state: str
    next_state: str
    failure_code: str | None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "transition_id": self.transition_id,
            "previous_state": self.previous_state,
            "next_state": self.next_state,
            "failure_code": self.failure_code,
        }


def project_events(jobs: Iterable[ProductJob]) -> Tuple[OperationalEvent, ...]:
    events = []
    for job in jobs:
        for transition in job.transitions:
            events.append(_event(job.job_id, transition))
    return tuple(sorted(events, key=lambda item: (item.job_id, item.transition_id)))


def _event(job_id: str, transition: JobTransition) -> OperationalEvent:
    return OperationalEvent(
        job_id=job_id,
        transition_id=transition.transition_id,
        previous_state=transition.previous_state.value,
        next_state=transition.next_state.value,
        failure_code=transition.failure_code.value if transition.failure_code else None,
    )
