"""Release construction from one explicit, already-resolved manifest payload."""

from __future__ import annotations

from typing import Any, Mapping

from planner_generator.release.models import ReleaseCandidate


def build_release_candidate(payload: Mapping[str, Any]) -> ReleaseCandidate:
    """Build without discovering artifacts or restating product facts elsewhere."""

    return ReleaseCandidate.from_dict(payload)
