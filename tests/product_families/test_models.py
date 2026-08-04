from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from planner_generator.product_families.models import (
    NavigationExpectation,
    ProductFamily,
)


def family_data(**overrides):
    data = {
        "family_id": "dated_navigable_planner",
        "date_hierarchy": ["year", "month", "week"],
        "calendar_relationships": ["year_contains_months", "month_contains_weeks"],
        "navigation_expectation": "required",
        "required_page_roles": ["cover", "index", "monthly_calendar", "weekly_schedule"],
        "optional_page_roles": ["academic_year_overview", "semester_overview", "assignment_tracker"],
        "supported_format_ids": ["us_letter_print", "a4_print", "tablet_4_3", "low_ink"],
        "variant_rules": ["monday_or_sunday_start", "dated_year_required"],
    }
    data.update(overrides)
    return data


def test_product_family_is_immutable_and_round_trips_closed_contract():
    family = ProductFamily.from_dict(family_data())

    assert family.navigation_expectation is NavigationExpectation.REQUIRED
    assert family.required_page_roles == (
        "cover",
        "index",
        "monthly_calendar",
        "weekly_schedule",
    )
    assert family.to_dict() == family_data()
    with pytest.raises(FrozenInstanceError):
        family.family_id = "other"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("changes", "match"),
    [
        ({"palette": ["beige"]}, "Unexpected product family"),
        ({"family_id": "beige_planner"}, "aesthetic"),
        ({"variant_rules": ["beige_feminine_style"]}, "aesthetic"),
        ({"optional_page_roles": ["weekly_schedule"]}, "both required and optional"),
        ({"supported_format_ids": []}, "supported format"),
        ({"required_page_roles": ["cover", "cover"]}, "duplicate"),
        ({"required_page_roles": "cover"}, "array"),
    ],
)
def test_product_family_rejects_aesthetics_and_invalid_behavior(changes, match):
    with pytest.raises((TypeError, ValueError), match=match):
        ProductFamily.from_dict(family_data(**changes))


def test_navigation_requirement_is_structural_not_visual():
    family = ProductFamily.from_dict(family_data())

    assert family.navigation_expectation is NavigationExpectation.REQUIRED
    assert not any(
        word in repr(family.to_dict()).lower()
        for word in ("font", "palette", "beige", "feminine", "typography")
    )
