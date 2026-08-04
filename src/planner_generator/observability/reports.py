"""Atomic Phase 6 report persistence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from planner_generator.campaign.io import atomic_write


def write_json_report(path: str | Path, payload: Any) -> Path:
    content = (json.dumps(payload, sort_keys=True, indent=2) + "\n").encode("utf-8")
    return atomic_write(Path(path), content)
