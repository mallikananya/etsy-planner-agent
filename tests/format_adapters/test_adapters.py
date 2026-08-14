from __future__ import annotations

import json
from pathlib import Path

import pytest

from planner_generator.format_adapters.base import (
    AdaptedPage,
    FormatAdapter,
    FormatAdapterRegistry,
    PageDimensions,
    PageMargins,
    SemanticPage,
    load_format_adapter,
    load_format_adapter_registry,
)


ROOT = Path(__file__).resolve().parents[2]


def _semantic_page() -> SemanticPage:
    return SemanticPage(
        page_role="weekly_schedule",
        semantic_purpose="Show weekly commitments and priorities together.",
        core_content={
            "week_label": "Week 1",
            "days": ("Monday", "Tuesday", "Wednesday"),
            "priorities": ("Submit assignment",),
        },
        required_sections=("week_label", "days", "priorities"),
        verified_capabilities=("fillable_writing_areas", "linked_navigation"),
        navigation_required=True,
        decorations=("fine_rule", "corner_ornament", "accent_block"),
    )


def test_registry_loads_all_adapters_in_deterministic_order() -> None:
    registry = load_format_adapter_registry(ROOT / "specs" / "format_adapters")

    assert registry.adapter_ids == (
        "a4_print.v1",
        "low_ink.v1",
        "tablet_4_3.v1",
        "us_letter_print.v1",
    )
    assert registry.get("missing") is None
    assert registry.require_for_format("a4_print").adapter_id == "a4_print.v1"
    with pytest.raises(KeyError, match="Unknown format adapter"):
        registry.require("missing")
    with pytest.raises(KeyError, match="Unknown format"):
        registry.require_for_format("legal_print")


def test_letter_a4_and_tablet_preserve_one_semantic_page() -> None:
    registry = load_format_adapter_registry(ROOT / "specs" / "format_adapters")
    source = _semantic_page()

    adapted = tuple(
        registry.require(adapter_id).adapt(source)
        for adapter_id in (
            "us_letter_print.v1",
            "a4_print.v1",
            "tablet_4_3.v1",
        )
    )

    assert {page.semantic_fingerprint for page in adapted} == {source.semantic_fingerprint}
    assert all(page.page_role == source.page_role for page in adapted)
    assert all(page.core_content == source.core_content for page in adapted)
    assert all(page.required_sections == source.required_sections for page in adapted)
    assert all(page.verified_capabilities == source.verified_capabilities for page in adapted)
    assert {page.dimensions.unit for page in adapted} == {"pt", "px"}
    assert adapted[0].dimensions.to_dict()["width"] == 612.0
    assert adapted[0].margins.to_dict()["left"] == 36.0


def test_low_ink_removes_only_decoration() -> None:
    adapter = load_format_adapter(
        ROOT / "specs" / "format_adapters" / "low_ink.v1.json"
    )
    source = _semantic_page()

    result = adapter.adapt(source)

    assert result.decorations == ()
    assert result.semantic_fingerprint == source.semantic_fingerprint
    assert result.core_content == source.core_content
    assert result.navigation_visible is True
    assert result.print_safe_colors is True
    assert FormatAdapter.from_dict(adapter.to_dict()) == adapter


def test_adapter_rejects_a_required_navigation_capability_it_cannot_show() -> None:
    payload = json.loads(
        (
            ROOT / "specs" / "format_adapters" / "tablet_4_3.v1.json"
        ).read_text(encoding="utf-8")
    )
    payload["adapter_id"] = "custom_tablet_4_3.v1"
    payload["navigation_visible"] = False
    adapter = FormatAdapter.from_dict(payload)

    with pytest.raises(ValueError, match="requires visible navigation"):
        adapter.adapt(_semantic_page())


def test_semantic_page_requires_declared_content_for_every_required_section() -> None:
    with pytest.raises(ValueError, match="required section.*missing"):
        SemanticPage(
            page_role="weekly_schedule",
            semantic_purpose="Weekly planning.",
            core_content={"days": ("Monday",)},
            required_sections=("days", "priorities"),
            verified_capabilities=(),
            navigation_required=False,
            decorations=(),
        )


def test_adapter_loader_rejects_duplicate_keys_and_oversized_files(tmp_path: Path) -> None:
    duplicate = tmp_path / "duplicate.json"
    duplicate.write_text('{"adapter_id":"one","adapter_id":"two"}', encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        load_format_adapter(duplicate)

    oversized = tmp_path / "oversized.json"
    oversized.write_bytes(b" " * 1_048_577)
    with pytest.raises(ValueError, match="byte limit"):
        load_format_adapter(oversized)

    canonical = json.loads(
        (ROOT / "specs" / "format_adapters" / "us_letter_print.v1.json").read_text(
            encoding="utf-8"
        )
    )
    canonical["medium"] = "tablet"
    wrong_medium = tmp_path / "us_letter_print.v1.json"
    wrong_medium.write_text(json.dumps(canonical), encoding="utf-8")
    with pytest.raises(ValueError, match="print medium"):
        load_format_adapter(wrong_medium)


def test_registry_and_geometry_reject_invalid_contract_values() -> None:
    adapter = load_format_adapter(
        ROOT / "specs" / "format_adapters" / "us_letter_print.v1.json"
    )
    with pytest.raises(ValueError, match="unique"):
        FormatAdapterRegistry((adapter, adapter))
    with pytest.raises(TypeError, match="FormatAdapter"):
        FormatAdapterRegistry((object(),))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="cannot be empty"):
        FormatAdapterRegistry(())
    with pytest.raises(ValueError, match="unit"):
        PageDimensions(100, 200, "mm")
    with pytest.raises(ValueError, match="greater than zero"):
        PageDimensions(0, 200, "pt")
    with pytest.raises(ValueError, match="between zero"):
        PageMargins(-1, 1, 1, 1)

    invalid_version = adapter.to_dict()
    invalid_version["adapter_id"] = "unversioned_adapter"
    with pytest.raises(ValueError, match="numeric .v version"):
        FormatAdapter.from_dict(invalid_version)


def test_any_low_ink_adapter_must_remove_decoration_and_be_print_safe() -> None:
    payload = json.loads(
        (ROOT / "specs" / "format_adapters" / "low_ink.v1.json").read_text(
            encoding="utf-8"
        )
    )
    payload["adapter_id"] = "custom_low_ink.v1"
    payload["strip_decorations"] = False

    with pytest.raises(ValueError, match="Low-ink adapters"):
        FormatAdapter.from_dict(payload)


def test_semantic_content_is_deeply_immutable_and_bounded() -> None:
    source = _semantic_page()
    with pytest.raises(TypeError):
        source.core_content["week_label"] = "Changed"  # type: ignore[index]

    with pytest.raises(ValueError, match="1 to"):
        SemanticPage(
            page_role="notes",
            semantic_purpose="Capture notes.",
            core_content={},
            required_sections=("notes",),
            verified_capabilities=(),
            navigation_required=False,
            decorations=(),
        )

    with pytest.raises(ValueError, match="normalized key collision"):
        SemanticPage(
            page_role="notes",
            semantic_purpose="Capture notes.",
            core_content={"notes": {" key ": "hidden", "key": "kept"}},
            required_sections=("notes",),
            verified_capabilities=(),
            navigation_required=False,
            decorations=(),
        )


def test_adapted_page_rejects_malformed_public_contract_fields() -> None:
    source = _semantic_page()
    valid = load_format_adapter(
        ROOT / "specs" / "format_adapters" / "us_letter_print.v1.json"
    ).adapt(source)
    values = dict(valid.__dict__)
    values["navigation_visible"] = "yes"

    with pytest.raises(TypeError, match="navigation_visible"):
        AdaptedPage(**values)
