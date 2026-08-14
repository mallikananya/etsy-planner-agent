from __future__ import annotations

import json
from pathlib import Path

import pytest

from planner_generator.product_specification import (
    load_product_specification,
    product_specification_from_json,
)
from planner_generator.product_specification.validation import validate_product_specification
from planner_generator.product_specification.loader import MAX_SPECIFICATION_BYTES


FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "product_specs" / "minimal_multiformat.json"


def test_loader_validates_fixture_at_file_boundary() -> None:
    specification = load_product_specification(FIXTURE)

    validate_product_specification(specification)
    assert specification.identity.product_id == "minimal-multiformat"


def test_string_loader_produces_same_immutable_contract() -> None:
    from_file = load_product_specification(FIXTURE)

    assert product_specification_from_json(FIXTURE.read_text(encoding="utf-8")) == from_file


@pytest.mark.parametrize(
    "mutate",
    [
        lambda data: data["identity"].update(product_name=None),
        lambda data: data.update(declared_page_count=True),
        lambda data: data["inventory"][0].update(repeat=True),
    ],
)
def test_loader_rejects_schema_scalar_type_coercion(mutate) -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    mutate(payload)

    with pytest.raises((TypeError, ValueError)):
        product_specification_from_json(json.dumps(payload))


def test_loader_rejects_nonstandard_nan_navigation_bounds() -> None:
    content = FIXTURE.read_text(encoding="utf-8").replace("0.72", "NaN", 1)

    with pytest.raises(ValueError, match="non-finite|NaN"):
        product_specification_from_json(content)


def test_loader_rejects_oversized_specification_before_parsing() -> None:
    with pytest.raises(ValueError, match="byte limit"):
        product_specification_from_json(" " * (MAX_SPECIFICATION_BYTES + 1))


@pytest.mark.parametrize(
    "mutate",
    [
        lambda data: data.update(seo_suggestions={"title": "must remain downstream"}),
        lambda data: data["identity"].update(opportunity_name="must remain advisory"),
        lambda data: data["inventory"][0]["page"].update(unknown_field=True),
    ],
)
def test_loader_rejects_noncanonical_extra_fields(mutate) -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    mutate(payload)

    with pytest.raises(ValueError, match="Unexpected"):
        product_specification_from_json(json.dumps(payload))
