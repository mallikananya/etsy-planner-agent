"""Data-driven Etsy shop and taxonomy capability snapshots."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

from planner_generator.product_specification.validation import (
    require_object_fields,
    validate_identifier,
    validate_sha256,
)


@dataclass(frozen=True)
class EtsyAttributeValue:
    property_id: int
    value_id: int
    value: str
    scale_id: int | None = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "EtsyAttributeValue":
        require_object_fields(
            data,
            ("property_id", "value_id", "value"),
            optional=("scale_id",),
            label="Etsy attribute value",
        )
        for field_name in ("property_id", "value_id"):
            item = data[field_name]
            if isinstance(item, bool) or not isinstance(item, int) or item < 1:
                raise ValueError("{} must be a positive integer.".format(field_name))
        value = data["value"]
        if not isinstance(value, str) or not value.strip() or "(" in value or ")" in value:
            raise ValueError("Etsy attribute value must be non-empty and contain no parentheses.")
        scale_id = data.get("scale_id")
        if scale_id is not None and (
            isinstance(scale_id, bool) or not isinstance(scale_id, int) or scale_id < 1
        ):
            raise ValueError("scale_id must be a positive integer when provided.")
        return cls(data["property_id"], data["value_id"], value.strip(), scale_id)

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "property_id": self.property_id,
            "value_id": self.value_id,
            "value": self.value,
        }
        if self.scale_id is not None:
            payload["scale_id"] = self.scale_id
        return payload


@dataclass(frozen=True)
class EtsyCapabilitySnapshot:
    schema_version: str
    shop_id: int
    retrieved_at: str
    source_response_sha256: str
    category_taxonomy_ids: Mapping[str, int]
    attribute_values: Mapping[str, Mapping[str, Mapping[str, EtsyAttributeValue]]]

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "EtsyCapabilitySnapshot":
        require_object_fields(
            data,
            (
                "schema_version",
                "shop_id",
                "retrieved_at",
                "source_response_sha256",
                "category_taxonomy_ids",
            ),
            optional=("attribute_values",),
            label="Etsy capability snapshot",
        )
        if data["schema_version"] != "1.0":
            raise ValueError("Unsupported Etsy capability schema_version.")
        shop_id = data["shop_id"]
        if isinstance(shop_id, bool) or not isinstance(shop_id, int) or shop_id < 1:
            raise ValueError("Etsy capability shop_id must be positive.")
        retrieved_at = data["retrieved_at"]
        if not isinstance(retrieved_at, str) or not retrieved_at.endswith("Z"):
            raise ValueError("retrieved_at must be an explicit UTC timestamp.")
        raw = data["category_taxonomy_ids"]
        if not isinstance(raw, Mapping) or not raw:
            raise ValueError("category_taxonomy_ids must be a non-empty mapping.")
        categories = {}
        for name, taxonomy_id in raw.items():
            category = validate_identifier(name, "category")
            if isinstance(taxonomy_id, bool) or not isinstance(taxonomy_id, int) or taxonomy_id < 1:
                raise ValueError("Every Etsy taxonomy ID must be a positive integer.")
            categories[category] = taxonomy_id
        attribute_values = _attribute_values(data.get("attribute_values", {}))
        return cls(
            schema_version="1.0",
            shop_id=shop_id,
            retrieved_at=retrieved_at,
            source_response_sha256=validate_sha256(data["source_response_sha256"], "source_response_sha256"),
            category_taxonomy_ids=MappingProxyType(dict(sorted(categories.items()))),
            attribute_values=attribute_values,
        )

    def taxonomy_id(self, category: str) -> int:
        try:
            return self.category_taxonomy_ids[category]
        except KeyError as exc:
            raise ValueError("Category is absent from the current Etsy capability snapshot.") from exc

    def attribute_value(self, category: str, attribute: str, value: str) -> EtsyAttributeValue:
        try:
            return self.attribute_values[category][attribute][value]
        except KeyError as exc:
            raise ValueError("Attribute value is absent from the current Etsy capability snapshot.") from exc

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "shop_id": self.shop_id,
            "retrieved_at": self.retrieved_at,
            "source_response_sha256": self.source_response_sha256,
            "category_taxonomy_ids": dict(self.category_taxonomy_ids),
            "attribute_values": {
                category: {
                    attribute: {
                        value: specification.to_dict()
                        for value, specification in values.items()
                    }
                    for attribute, values in attributes.items()
                }
                for category, attributes in self.attribute_values.items()
            },
        }


def _attribute_values(
    raw: object,
) -> Mapping[str, Mapping[str, Mapping[str, EtsyAttributeValue]]]:
    if not isinstance(raw, Mapping):
        raise TypeError("attribute_values must be a mapping.")
    categories = {}
    for category, raw_attributes in raw.items():
        category_id = validate_identifier(category, "attribute category")
        if not isinstance(raw_attributes, Mapping):
            raise TypeError("attribute category entries must be mappings.")
        attributes = {}
        for attribute, raw_values in raw_attributes.items():
            attribute_id = validate_identifier(attribute, "attribute name")
            if not isinstance(raw_values, Mapping):
                raise TypeError("attribute values must be mappings.")
            values = {
                validate_identifier(value, "attribute value id"): EtsyAttributeValue.from_dict(specification)
                for value, specification in raw_values.items()
            }
            attributes[attribute_id] = MappingProxyType(dict(sorted(values.items())))
        categories[category_id] = MappingProxyType(dict(sorted(attributes.items())))
    return MappingProxyType(dict(sorted(categories.items())))


def load_capability_snapshot(path: str | Path) -> EtsyCapabilitySnapshot:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise ValueError("Etsy capability path must be an existing non-symlink file.")
    if source.stat().st_size > 2 * 1024 * 1024:
        raise ValueError("Etsy capability snapshot exceeds the configured byte limit.")
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Etsy capability snapshot is invalid UTF-8 JSON.") from exc
    if not isinstance(payload, dict):
        raise TypeError("Etsy capability snapshot must be a JSON object.")
    return EtsyCapabilitySnapshot.from_dict(payload)
