"""Explicit-path loading and atomic persistence for ReleaseCandidate manifests."""

from __future__ import annotations

import json
from pathlib import Path

from planner_generator.campaign.io import atomic_write
from planner_generator.release.models import ReleaseCandidate


MAX_RELEASE_MANIFEST_BYTES = 2 * 1024 * 1024


def load_release_candidate(path: str | Path) -> ReleaseCandidate:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise ValueError("Release candidate path must be an existing non-symlink file.")
    if source.stat().st_size > MAX_RELEASE_MANIFEST_BYTES:
        raise ValueError("Release candidate manifest exceeds the configured byte limit.")
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Release candidate manifest is not valid UTF-8 JSON.") from exc
    if not isinstance(payload, dict):
        raise TypeError("Release candidate manifest must contain a JSON object.")
    return ReleaseCandidate.from_dict(payload)


def write_release_candidate(candidate: ReleaseCandidate, path: str | Path) -> Path:
    if not isinstance(candidate, ReleaseCandidate):
        raise TypeError("candidate must be a ReleaseCandidate.")
    content = (json.dumps(candidate.to_dict(), indent=2, sort_keys=True) + "\n").encode("utf-8")
    return atomic_write(path, content)
