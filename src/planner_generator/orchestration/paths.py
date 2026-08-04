"""Deterministic and symlink-confined Phase 6 run paths."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from planner_generator.product_specification.validation import validate_identifier


@dataclass(frozen=True)
class OrchestrationRunPaths:
    output_root: Path
    product_id: str
    revision: int
    run_id: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "output_root", Path(self.output_root).resolve())
        validate_identifier(self.product_id, "product_id")
        validate_identifier(self.run_id, "run_id")
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 1:
            raise ValueError("revision must be a positive integer.")

    @property
    def run_root(self) -> Path:
        return self.output_root / "runs" / self.product_id / "revision-{}".format(self.revision) / self.run_id

    @property
    def history_path(self) -> Path:
        return self.run_root / "history" / "job-history.json"

    @property
    def review_package_path(self) -> Path:
        return self.run_root / "review" / "release-review-package.json"

    def attempt_stage_root(self, attempt: int, stage: str) -> Path:
        if isinstance(attempt, bool) or not isinstance(attempt, int) or attempt < 1:
            raise ValueError("attempt must be a positive integer.")
        validate_identifier(stage, "stage")
        return self.run_root / "attempts" / "attempt-{:03d}".format(attempt) / stage

    def prepare_run_root(self) -> Path:
        root = self.output_root
        root.mkdir(parents=True, exist_ok=True)
        trusted = root.resolve()
        current = trusted
        for component in ("runs", self.product_id, "revision-{}".format(self.revision), self.run_id):
            current = current / component
            if current.is_symlink():
                raise ValueError("Orchestration run path cannot contain a symlink: {}".format(current))
            current.mkdir(exist_ok=True)
            try:
                current.resolve().relative_to(trusted)
            except ValueError as error:
                raise ValueError("Orchestration run path escaped its output root.") from error
        return current

    def prepare_destination(self, destination: Path) -> Path:
        run_root = self.prepare_run_root()
        candidate = destination if destination.is_absolute() else run_root / destination
        try:
            relative = candidate.relative_to(run_root)
        except ValueError as error:
            raise ValueError("Destination must remain inside the explicit product run.") from error
        current = run_root
        for component in relative.parts[:-1]:
            current = current / component
            if current.is_symlink():
                raise ValueError("Destination cannot contain symlinks: {}".format(current))
            current.mkdir(exist_ok=True)
        if candidate.is_symlink():
            raise ValueError("Destination cannot be a symlink.")
        return candidate
