from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Union

from planner_generator.product_specification.validation import validate_identifier


PathLike = Union[str, Path]


@dataclass(frozen=True)
class ProductRunPaths:
    """Deterministic, side-effect-free paths for one product render run."""

    output_root: PathLike
    product_id: str
    revision: str
    run_id: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "output_root", Path(self.output_root).resolve())
        validate_identifier(self.product_id, "product_id")
        validate_identifier(self.revision, "revision")
        validate_identifier(self.run_id, "run_id")

    def prepare_run_root(self) -> Path:
        """Create the coordinate tree while rejecting internal symlink redirects."""

        output_root = Path(self.output_root)
        output_root.mkdir(parents=True, exist_ok=True)
        trusted_root = output_root.resolve()
        current = trusted_root
        for component in (self.product_id, "revisions", self.revision, "runs", self.run_id):
            current = current / component
            if current.is_symlink():
                raise ValueError("Canonical run path cannot contain symlinks: {}".format(current))
            current.mkdir(exist_ok=True)
            try:
                current.resolve().relative_to(trusted_root)
            except ValueError as error:
                raise ValueError("Canonical run path escapes the output root: {}".format(current)) from error
        return current

    def prepare_destination(self, destination: str | Path) -> Path:
        """Prepare one destination whose parents remain inside this run root."""

        run_root = self.prepare_run_root()
        candidate = Path(destination)
        if not candidate.is_absolute():
            candidate = run_root / candidate
        try:
            relative = candidate.relative_to(run_root)
        except ValueError as error:
            raise ValueError("Artifact destination must stay inside the canonical run root.") from error
        current = run_root
        for component in relative.parts[:-1]:
            current = current / component
            if current.is_symlink():
                raise ValueError("Artifact destination cannot contain symlinks: {}".format(current))
            current.mkdir(exist_ok=True)
            try:
                current.resolve().relative_to(run_root.resolve())
            except ValueError as error:
                raise ValueError("Artifact destination escapes the canonical run root.") from error
        if candidate.is_symlink():
            raise ValueError("Artifact destination cannot be a symlink: {}".format(candidate))
        return candidate

    @property
    def product_root(self) -> Path:
        return self.output_root / self.product_id

    @property
    def revision_root(self) -> Path:
        return self.product_root / "revisions" / self.revision

    @property
    def run_root(self) -> Path:
        return self.revision_root / "runs" / self.run_id

    def pdf_path(self, format_id: str) -> Path:
        validate_identifier(format_id, "format_id")
        return self.run_root / "canonical" / "pdf" / format_id / "{}.pdf".format(self.product_id)

    def preview_path(self, format_id: str, page_number: int) -> Path:
        validate_identifier(format_id, "format_id")
        if isinstance(page_number, bool) or not isinstance(page_number, int) or page_number < 1:
            raise ValueError("page_number must be a positive integer.")
        return (
            self.run_root
            / "canonical"
            / "previews"
            / format_id
            / "page-{:04d}.png".format(page_number)
        )

    @property
    def minimal_contact_sheet_path(self) -> Path:
        return self.run_root / "review" / "minimal-contact-sheet.png"

    @property
    def artifact_manifest_path(self) -> Path:
        return self.run_root / "manifests" / "artifact-manifest.json"

    @property
    def quality_report_path(self) -> Path:
        return self.run_root / "manifests" / "quality-report.json"

    @property
    def workflow_state_path(self) -> Path:
        return self.run_root / "workflow" / "state.json"
