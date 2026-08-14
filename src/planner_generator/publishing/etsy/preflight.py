"""Etsy release preflight entrypoint."""

from planner_generator.release.validation import (
    ReleasePreflightReport,
    ReleaseValidationError,
    validate_release_candidate,
)

run_etsy_preflight = validate_release_candidate

__all__ = [
    "ReleasePreflightReport",
    "ReleaseValidationError",
    "run_etsy_preflight",
]
