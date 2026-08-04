"""Bounded, local-first autonomous product orchestration."""

from typing import Any

from .models import FailureCode, JobState, ProductJob

__all__ = [
    "DailyProductionPolicy",
    "FailureCode",
    "JobState",
    "ProductJob",
    "ProductionScheduler",
]


def __getattr__(name: str) -> Any:
    if name in {"DailyProductionPolicy", "ProductionScheduler"}:
        from .scheduler import DailyProductionPolicy, ProductionScheduler

        return {
            "DailyProductionPolicy": DailyProductionPolicy,
            "ProductionScheduler": ProductionScheduler,
        }[name]
    raise AttributeError(name)
