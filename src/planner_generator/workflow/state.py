from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Dict


class RunStage(str, Enum):
    VALIDATED = "VALIDATED"
    RENDERING = "RENDERING"
    RENDERED = "RENDERED"
    QUALITY_EVALUATED = "QUALITY_EVALUATED"


@dataclass(frozen=True)
class RunState:
    stage: RunStage
    decision: str | None = None

    def to_dict(self) -> Dict[str, object]:
        data: Dict[str, object] = {"schema_version": "1.0", "stage": self.stage.value}
        if self.decision is not None:
            data["decision"] = self.decision
        return data


def write_run_state(path: str | Path, stage: RunStage, decision: str | None = None) -> Path:
    """Atomically record the deterministic lifecycle state for one isolated run."""

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(RunState(stage, decision).to_dict(), indent=2, sort_keys=True) + "\n"
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=".{}-".format(destination.name), suffix=".tmp", dir=str(destination.parent)
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, destination)
    except BaseException:
        try:
            Path(temporary_name).unlink()
        except FileNotFoundError:
            pass
        raise
    return destination
