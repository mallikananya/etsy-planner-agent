from __future__ import annotations

from planner_generator.cli.main import main as canonical_main


def main(argv: list[str] | None = None) -> None:
    """Compatibility entrypoint for the canonical Phase 1 CLI."""

    canonical_main(argv)
