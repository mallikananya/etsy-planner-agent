from __future__ import annotations

import copy
import json
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from planner_generator.product_specification import (
    ProductSpecification,
    SpecPurpose,
    canonical_sha256,
    identity_sha256,
)


FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "product_specs" / "minimal_multiformat.json"


def fixture_payload() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_minimal_fixture_has_two_pages_two_formats_one_link_and_fixture_purpose() -> None:
    spec = ProductSpecification.from_dict(fixture_payload())

    assert spec.purpose is SpecPurpose.FOUNDATION_FIXTURE
    assert spec.declared_page_count == 2
    assert spec.actual_page_count == 2
    assert [item.format_id for item in spec.formats] == ["a4", "us-letter"]
    assert len(spec.navigation) == 1


def test_specification_is_deeply_immutable() -> None:
    spec = ProductSpecification.from_dict(fixture_payload())

    with pytest.raises(FrozenInstanceError):
        spec.revision = "r2"  # type: ignore[misc]
    with pytest.raises(TypeError):
        spec.theme["colors"]["background"] = "#000000"  # type: ignore[index]
    with pytest.raises(AttributeError):
        spec.inventory.append(spec.inventory[0])  # type: ignore[attr-defined]
    with pytest.raises(TypeError):
        spec.inventory[0].page.sections[0].fields["count"] = 99  # type: ignore[index]


def test_round_trip_is_canonical_and_stable() -> None:
    spec = ProductSpecification.from_dict(fixture_payload())

    assert ProductSpecification.from_dict(spec.to_dict()) == spec
    assert canonical_sha256(spec) == canonical_sha256(spec.to_dict())


def test_product_identity_hash_uses_only_explicitly_accepted_identity() -> None:
    first = fixture_payload()
    second = fixture_payload()
    second["theme"]["colors"]["background"] = "#fafafa"
    first_spec = ProductSpecification.from_dict(first)
    second_spec = ProductSpecification.from_dict(second)

    assert identity_sha256(first_spec) == identity_sha256(second_spec)
    assert canonical_sha256(first_spec) != canonical_sha256(second_spec)


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda data: data.update(declared_page_count=3), "declared_page_count"),
        (
            lambda data: data["navigation"][0].update(target_page_id="missing"),
            "target_page_id",
        ),
        (
            lambda data: data["formats"].__setitem__(1, copy.deepcopy(data["formats"][0])),
            "Duplicate format_id",
        ),
        (
            lambda data: data["inventory"].append(copy.deepcopy(data["inventory"][0])),
            "Duplicate page_id",
        ),
        (
            lambda data: data["inventory"][0]["page"]["sections"].append(
                copy.deepcopy(data["inventory"][0]["page"]["sections"][0])
            ),
            "Duplicate section_id",
        ),
        (
            lambda data: data.update(capabilities=["pdf_export", "telepathy"]),
            "Unsupported capability",
        ),
        (
            lambda data: data.update(requested_claim_ids=["printable", "guaranteed_sales"]),
            "Unsupported claim",
        ),
        (
            lambda data: data.update(requested_claim_ids=["fillable_pdf"]),
            "requires a supported capability",
        ),
        (
            lambda data: data["navigation"][0].update(bounds=[0.9, 0.9, 0.2, 0.2]),
            "normalized page coordinates",
        ),
        (
            lambda data: (
                data.update(declared_page_count=201),
                data["inventory"][0].update(repeat=200),
            ),
            "cannot exceed 200 pages",
        ),
        (
            lambda data: data["assets"].append(
                {"asset_id": "font", "path": "assets/font.ttf", "origin": "bundled", "license": ""}
            ),
            "license",
        ),
        (
            lambda data: data["assets"].append(
                {
                    "asset_id": "font",
                    "path": "assets/font.ttf",
                    "origin": "bundled",
                    "license": "MIT or proprietary",
                }
            ),
            "ambiguous",
        ),
        (
            lambda data: data["formats"][0].update(media_type="image/png"),
            "only media_type application/pdf",
        ),
        (
            lambda data: data["formats"][0].update(page_size_id="unsupported"),
            "page_size_id must be a4, letter, or tablet_4_3",
        ),
        (
            lambda data: data["assets"].append(
                {
                    "asset_id": "font",
                    "path": "assets/font.ttf",
                    "origin": "bundled",
                    "license": "free commercial use",
                }
            ),
            "not an approved",
        ),
    ],
)
def test_invalid_contracts_are_rejected(mutate, message: str) -> None:
    payload = fixture_payload()
    mutate(payload)

    with pytest.raises(ValueError, match=message):
        ProductSpecification.from_dict(payload)


def test_duplicate_capabilities_navigation_and_assets_are_rejected() -> None:
    for key in ("capabilities", "navigation"):
        payload = fixture_payload()
        payload[key].append(copy.deepcopy(payload[key][0]))

        with pytest.raises(ValueError, match="Duplicate"):
            ProductSpecification.from_dict(payload)

    payload = fixture_payload()
    asset = {
        "asset_id": "font",
        "path": "assets/font.ttf",
        "origin": "bundled",
        "license": "OFL-1.1",
    }
    payload["assets"] = [asset, copy.deepcopy(asset)]
    with pytest.raises(ValueError, match="Duplicate"):
        ProductSpecification.from_dict(payload)


@pytest.mark.parametrize("field", ["product_id", "revision"])
def test_unsafe_coordinate_ids_are_rejected(field: str) -> None:
    payload = fixture_payload()
    if field == "product_id":
        payload["identity"][field] = "../escape"
    else:
        payload[field] = "../escape"

    with pytest.raises(ValueError, match=field):
        ProductSpecification.from_dict(payload)


def test_phase_one_format_count_caps_total_rendered_page_work() -> None:
    payload = fixture_payload()
    payload["declared_page_count"] = 134
    payload["inventory"][0]["repeat"] = 133
    payload["formats"].append(
        {
            "format_id": "third-pdf",
            "media_type": "application/pdf",
            "page_size_id": "letter",
        }
    )

    with pytest.raises(ValueError, match="at most 2 formats"):
        ProductSpecification.from_dict(payload)
