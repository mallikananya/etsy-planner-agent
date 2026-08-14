from __future__ import annotations

from typing import Callable, Sequence

from planner_generator.campaign.models import MarketingAttempt
from planner_generator.quality.models import QAResult, RevisionDecision, decide_revision

from .models import RevisionAttempt, RevisionOutcome


def run_bounded_revision(
    *,
    build: Callable[[int], MarketingAttempt],
    evaluate: Callable[[MarketingAttempt], Sequence[QAResult]],
    retry_budget: int,
) -> RevisionOutcome:
    if isinstance(retry_budget, bool) or not isinstance(retry_budget, int) or not 0 <= retry_budget <= 10:
        raise ValueError("retry_budget must be an integer between 0 and 10.")
    history = []
    for attempt_number in range(1, retry_budget + 2):
        candidate = build(attempt_number)
        results = tuple(evaluate(candidate))
        if not results:
            raise ValueError("Revision evaluation must return at least one QA result.")
        decision = decide_revision(results)
        history.append(
            RevisionAttempt(
                attempt=attempt_number,
                campaign_id=candidate.campaign_id,
                decision=decision,
                results=results,
            )
        )
        if decision is RevisionDecision.PASS:
            return RevisionOutcome(RevisionDecision.PASS, attempt_number, tuple(history), retry_budget)
        if decision is RevisionDecision.BLOCK:
            return RevisionOutcome(RevisionDecision.BLOCK, None, tuple(history), retry_budget)
    return RevisionOutcome(RevisionDecision.ESCALATE, None, tuple(history), retry_budget)
