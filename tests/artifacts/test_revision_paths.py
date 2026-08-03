from pathlib import Path

from planner_generator.artifacts import ProductRunPaths


def test_revision_and_run_coordinates_cannot_collide(tmp_path: Path) -> None:
    first_revision = ProductRunPaths(tmp_path, "weekly-kit", "r1", "run-001")
    second_revision = ProductRunPaths(tmp_path, "weekly-kit", "r2", "run-001")
    second_run = ProductRunPaths(tmp_path, "weekly-kit", "r1", "run-002")

    assert len({first_revision.run_root, second_revision.run_root, second_run.run_root}) == 3
