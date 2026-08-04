from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from planner_generator.content_profiles.models import ContentProfile


def profile_data(**overrides):
    data = {
        "niche_id": "student_planning",
        "target_buyer": "Students balancing classes, assignments, and deadlines",
        "functional_job": "Make academic commitments visible and manageable",
        "compatible_product_families": ["dated_navigable_planner"],
        "required_page_roles": [
            "academic_year_overview",
            "semester_overview",
            "monthly_calendar",
            "weekly_schedule",
            "assignment_tracker",
        ],
        "optional_page_roles": ["grade_tracker", "study_plan", "reading_log"],
        "common_use_cases": ["plan a semester", "track assignment deadlines"],
        "content_vocabulary": ["semester", "course", "assignment", "deadline"],
        "buyer_objections": ["too much setup", "not enough writing room"],
        "buyer_priorities": ["deadline visibility", "class organization"],
        "useful_variants": ["college", "secondary_school"],
        "unsupported_claims": ["guarantees_higher_grades"],
        "reference_patterns": ["weekly_choice_visibility", "structured_medium_density"],
    }
    data.update(overrides)
    return data


def test_content_profile_is_immutable_and_round_trips():
    profile = ContentProfile.from_dict(profile_data())

    assert profile.compatible_product_families == ("dated_navigable_planner",)
    assert profile.to_dict() == profile_data()
    with pytest.raises(FrozenInstanceError):
        profile.niche_id = "other"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("changes", "match"),
    [
        ({"palette": ["blue"]}, "Unexpected content profile"),
        ({"required_page_roles": []}, "required page role"),
        ({"optional_page_roles": ["monthly_calendar"]}, "both required and optional"),
        ({"compatible_product_families": []}, "compatible product famil"),
        ({"buyer_priorities": ["same", "same"]}, "duplicate"),
    ],
)
def test_content_profile_rejects_visual_authority_and_invalid_content(changes, match):
    with pytest.raises((TypeError, ValueError), match=match):
        ContentProfile.from_dict(profile_data(**changes))
