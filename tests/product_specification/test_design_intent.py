from __future__ import annotations

import copy
import json
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from planner_generator.product_specification import DesignIntent, ProductSpecification


FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "product_specs"
    / "minimal_multiformat.json"
)


def _phase3_payload() -> dict:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    payload["purpose"] = "test"
    payload["formats"] = [
        {
            "format_id": "us_letter_print",
            "media_type": "application/pdf",
            "page_size_id": "letter",
        },
        {
            "format_id": "a4_print",
            "media_type": "application/pdf",
            "page_size_id": "a4",
        },
        {
            "format_id": "tablet_4_3",
            "media_type": "application/pdf",
            "page_size_id": "tablet_4_3",
        },
        {
            "format_id": "low_ink",
            "media_type": "application/pdf",
            "page_size_id": "letter",
        },
    ]
    payload["design_intent"] = {
        "product_family_id": "dated_navigable_planner",
        "niche_profile_id": "student_planning",
        "preferred_design_profile_ids": ["academic_editorial.v1"],
        "format_adapter_ids": [
            "us_letter_print.v1",
            "a4_print.v1",
            "tablet_4_3.v1",
            "low_ink.v1",
        ],
        "autonomous": False,
    }
    return payload


def test_phase3_design_intent_is_immutable_and_round_trips_without_changing_identity() -> None:
    specification = ProductSpecification.from_dict(_phase3_payload())

    assert specification.design_intent == DesignIntent(
        product_family_id="dated_navigable_planner",
        niche_profile_id="student_planning",
        preferred_design_profile_ids=("academic_editorial.v1",),
        format_adapter_ids=(
            "us_letter_print.v1",
            "a4_print.v1",
            "tablet_4_3.v1",
            "low_ink.v1",
        ),
        autonomous=False,
    )
    assert [item.page_size_id for item in specification.formats] == [
        "letter",
        "a4",
        "tablet_4_3",
        "letter",
    ]
    assert ProductSpecification.from_dict(specification.to_dict()) == specification
    with pytest.raises(FrozenInstanceError):
        specification.design_intent.autonomous = True  # type: ignore[misc]


@pytest.mark.parametrize(
    "mutation, message",
    [
        (
            lambda data: data["design_intent"].update(
                product_family_id="../dated-planner"
            ),
            "product_family_id",
        ),
        (
            lambda data: data["design_intent"]["format_adapter_ids"].append(
                "a4_print.v1"
            ),
            "Duplicate",
        ),
        (
            lambda data: data["design_intent"].update(autonomous="yes"),
            "autonomous",
        ),
        (
            lambda data: data["design_intent"].update(
                unknown_design_authority="legacy-theme"
            ),
            "Unexpected",
        ),
    ],
)
def test_phase3_design_intent_rejects_unsafe_ambiguous_or_extra_values(
    mutation, message: str
) -> None:
    payload = _phase3_payload()
    mutation(payload)

    with pytest.raises((TypeError, ValueError), match=message):
        ProductSpecification.from_dict(payload)


def test_design_profile_preferences_cannot_mutate_accepted_product_identity() -> None:
    first = _phase3_payload()
    second = copy.deepcopy(first)
    second["design_intent"]["preferred_design_profile_ids"] = [
        "warm_home_management.v1"
    ]

    first_specification = ProductSpecification.from_dict(first)
    second_specification = ProductSpecification.from_dict(second)

    assert first_specification.identity == second_specification.identity
    assert (
        first_specification.design_intent.preferred_design_profile_ids
        != second_specification.design_intent.preferred_design_profile_ids
    )
