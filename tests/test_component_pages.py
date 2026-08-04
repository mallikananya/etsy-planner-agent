from pathlib import Path

import pytest

from planner_generator.planner_specs.loader import load_bundle_spec, load_page_spec


ROOT = Path(__file__).resolve().parents[1]
COMPONENT_PAGE_IDS = [
    "adhd_task_dump",
    "assignment_tracker",
    "cleaning_reset",
    "content_planner",
    "deadline_tracker",
    "daily_planner",
    "habit_tracker",
    "meal_planner",
    "monthly_overview",
    "notes_page",
    "nervous_system_reset",
    "payday_planner",
    "budget_snapshot",
    "gratitude_journal",
    "brain_dump",
    "goal_planner",
    "sunday_reset",
    "weekly_reset",
    "workout_wellness_tracker",
]


@pytest.mark.parametrize("page_id", COMPONENT_PAGE_IDS)
def test_component_page_specs_load(page_id):
    page = load_page_spec(ROOT / f"specs/pages/{page_id}.json")

    assert page.id == page_id
    assert page.sections


def test_component_showcase_bundle_remains_declarative():
    bundle = load_bundle_spec(ROOT / "specs/bundles/component_showcase.json")

    assert bundle.id == "component_showcase"
    assert sum(page.repeat for page in bundle.pages) * bundle.sequence_repeat == 10
    assert bundle.metadata["page_count"] == 50
    assert bundle.metadata["bundle_strategy"] == "soft_life_reset"
