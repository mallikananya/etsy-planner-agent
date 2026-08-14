"""Immutable semantic page-template contracts for the Phase 3 creative platform."""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Mapping, Sequence, Tuple


TEMPLATE_SCHEMA_VERSION = "1.0"
MAX_COLLECTION_ITEMS = 64
MAX_LAYOUT_REGIONS = 32
MAX_TEXT_LENGTH = 500
SUPPORTED_FORMAT_IDS = frozenset(
    {"us_letter_print", "a4_print", "tablet_4_3", "low_ink"}
)
_IDENTIFIER = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")


class TemplateMaturity(str, Enum):
    EXPERIMENTAL = "experimental"
    VALIDATED = "validated"
    PRODUCTION = "production"
    DEPRECATED = "deprecated"

    @property
    def autonomous_eligible(self) -> bool:
        return self is TemplateMaturity.PRODUCTION


def _closed_fields(data: Mapping[str, Any], fields: Sequence[str], label: str) -> None:
    if not isinstance(data, Mapping):
        raise TypeError("{} must be a mapping.".format(label))
    expected = set(fields)
    actual = set(data)
    missing = expected - actual
    unexpected = actual - expected
    if missing:
        raise ValueError(
            "Missing {} field(s): {}".format(label, ", ".join(sorted(missing)))
        )
    if unexpected:
        raise ValueError(
            "Unexpected {} field(s): {}".format(label, ", ".join(sorted(unexpected)))
        )


def _identifier(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError(
            "{} must be a lowercase path-safe identifier.".format(field_name)
        )
    return value


def _nonempty_text(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("{} must not be empty.".format(field_name))
    if len(value) > MAX_TEXT_LENGTH:
        raise ValueError(
            "{} exceeds the {} character limit.".format(field_name, MAX_TEXT_LENGTH)
        )
    return value.strip()


def _identifier_tuple(
    values: Sequence[str], field_name: str, *, allow_empty: bool = True
) -> Tuple[str, ...]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        raise TypeError("{} must be an array of identifiers.".format(field_name))
    items = tuple(_identifier(item, field_name) for item in values)
    if not allow_empty and not items:
        raise ValueError("{} must not be empty.".format(field_name))
    if len(items) > MAX_COLLECTION_ITEMS:
        raise ValueError(
            "{} supports at most {} values.".format(field_name, MAX_COLLECTION_ITEMS)
        )
    if len(items) != len(set(items)):
        raise ValueError("Duplicate {} values are not allowed.".format(field_name))
    return items


def _array_tuple(value: Any, field_name: str) -> Tuple[Any, ...]:
    if not isinstance(value, (list, tuple)):
        raise TypeError("{} must be an array.".format(field_name))
    return tuple(value)


def _bounds(values: Sequence[float]) -> Tuple[float, float, float, float]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        raise TypeError("bounds must contain four JSON numbers.")
    if len(values) != 4:
        raise ValueError("bounds must contain x, y, width, and height.")
    if any(isinstance(item, bool) or not isinstance(item, (int, float)) for item in values):
        raise TypeError("bounds must contain four JSON numbers.")
    normalized = tuple(float(item) for item in values)
    if any(not math.isfinite(item) for item in normalized):
        raise ValueError("bounds cannot contain non-finite numbers.")
    x, y, width, height = normalized
    if x < 0 or y < 0 or width <= 0 or height <= 0:
        raise ValueError("bounds require non-negative x/y and positive width/height.")
    if x + width > 1 or y + height > 1:
        raise ValueError("bounds must fit within normalized page coordinates.")
    return (x, y, width, height)


@dataclass(frozen=True)
class LayoutRegion:
    """One semantic region in a page composition using normalized coordinates."""

    region_id: str
    semantic_role: str
    required_content_fields: Tuple[str, ...]
    optional_content_fields: Tuple[str, ...]
    bounds: Tuple[float, float, float, float]

    def __post_init__(self) -> None:
        _identifier(self.region_id, "region_id")
        _identifier(self.semantic_role, "semantic_role")
        required = _identifier_tuple(
            self.required_content_fields, "region required_content_fields"
        )
        optional = _identifier_tuple(
            self.optional_content_fields, "region optional_content_fields"
        )
        overlap = set(required).intersection(optional)
        if overlap:
            raise ValueError(
                "Region content fields cannot be both required and optional: {}".format(
                    ", ".join(sorted(overlap))
                )
            )
        object.__setattr__(self, "required_content_fields", required)
        object.__setattr__(self, "optional_content_fields", optional)
        object.__setattr__(self, "bounds", _bounds(self.bounds))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "LayoutRegion":
        fields = (
            "region_id",
            "semantic_role",
            "required_content_fields",
            "optional_content_fields",
            "bounds",
        )
        _closed_fields(data, fields, "layout region")
        return cls(
            region_id=data["region_id"],
            semantic_role=data["semantic_role"],
            required_content_fields=_array_tuple(
                data["required_content_fields"], "region required_content_fields"
            ),
            optional_content_fields=_array_tuple(
                data["optional_content_fields"], "region optional_content_fields"
            ),
            bounds=_array_tuple(data["bounds"], "region bounds"),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "region_id": self.region_id,
            "semantic_role": self.semantic_role,
            "required_content_fields": list(self.required_content_fields),
            "optional_content_fields": list(self.optional_content_fields),
            "bounds": list(self.bounds),
        }


@dataclass(frozen=True)
class TemplateManifest:
    """Closed, versioned metadata and semantic geometry for one page variant."""

    schema_version: str
    template_id: str
    template_type: str
    page_role: str
    semantic_purpose: str
    composition_variant: str
    maturity: TemplateMaturity
    supported_product_families: Tuple[str, ...]
    supported_niches: Tuple[str, ...]
    supported_formats: Tuple[str, ...]
    required_content_fields: Tuple[str, ...]
    optional_content_fields: Tuple[str, ...]
    layout_regions: Tuple[LayoutRegion, ...]
    typographic_roles: Tuple[str, ...]
    density_range: Tuple[float, float]
    required_asset_ids: Tuple[str, ...]
    allowed_asset_purposes: Tuple[str, ...]
    navigation_anchors: Tuple[str, ...]
    known_failure_conditions: Tuple[str, ...]
    qa_policy_id: str
    validated_reference_patterns: Tuple[str, ...]
    compatible_design_profiles: Tuple[str, ...]
    compatible_mockups: Tuple[str, ...]
    compatible_campaign_slides: Tuple[str, ...]

    def __post_init__(self) -> None:
        if self.schema_version != TEMPLATE_SCHEMA_VERSION:
            raise ValueError("Unsupported template schema_version.")
        _identifier(self.template_id, "template_id")
        if self.template_type != "page_family":
            raise ValueError("template_type must be page_family.")
        _identifier(self.page_role, "page_role")
        _nonempty_text(self.semantic_purpose, "semantic_purpose")
        _identifier(self.composition_variant, "composition_variant")
        object.__setattr__(self, "maturity", TemplateMaturity(self.maturity))

        tuple_fields = (
            ("supported_product_families", False),
            ("supported_niches", False),
            ("supported_formats", False),
            ("required_content_fields", False),
            ("optional_content_fields", True),
            ("typographic_roles", False),
            ("required_asset_ids", True),
            ("allowed_asset_purposes", True),
            ("navigation_anchors", True),
            ("known_failure_conditions", True),
            ("validated_reference_patterns", True),
            ("compatible_design_profiles", False),
            ("compatible_mockups", True),
            ("compatible_campaign_slides", True),
        )
        for field_name, allow_empty in tuple_fields:
            object.__setattr__(
                self,
                field_name,
                _identifier_tuple(
                    getattr(self, field_name), field_name, allow_empty=allow_empty
                ),
            )
        unsupported_formats = set(self.supported_formats) - SUPPORTED_FORMAT_IDS
        if unsupported_formats:
            raise ValueError(
                "Unsupported supported_formats: {}".format(
                    ", ".join(sorted(unsupported_formats))
                )
            )
        overlap = set(self.required_content_fields).intersection(
            self.optional_content_fields
        )
        if overlap:
            raise ValueError(
                "Content fields cannot be both required and optional: {}".format(
                    ", ".join(sorted(overlap))
                )
            )
        self._validate_regions()
        object.__setattr__(self, "density_range", self._validated_density_range())
        _identifier(self.qa_policy_id, "qa_policy_id")
        if self.maturity is TemplateMaturity.PRODUCTION:
            required_metadata = (
                "known_failure_conditions",
                "validated_reference_patterns",
                "compatible_mockups",
                "compatible_campaign_slides",
            )
            missing_metadata = tuple(
                field_name
                for field_name in required_metadata
                if not getattr(self, field_name)
            )
            if missing_metadata:
                raise ValueError(
                    "Production templates require metadata for: {}.".format(
                        ", ".join(missing_metadata)
                    )
                )

    def _validate_regions(self) -> None:
        regions = tuple(self.layout_regions)
        if not regions or len(regions) > MAX_LAYOUT_REGIONS:
            raise ValueError(
                "layout_regions must contain between 1 and {} regions.".format(
                    MAX_LAYOUT_REGIONS
                )
            )
        if any(not isinstance(item, LayoutRegion) for item in regions):
            raise TypeError("layout_regions must contain LayoutRegion values.")
        region_ids = tuple(item.region_id for item in regions)
        if len(region_ids) != len(set(region_ids)):
            raise ValueError("Duplicate layout region IDs are not allowed.")
        declared = set(self.required_content_fields).union(self.optional_content_fields)
        used = {
            field_name
            for region in regions
            for field_name in (
                region.required_content_fields + region.optional_content_fields
            )
        }
        undeclared = used - declared
        if undeclared:
            raise ValueError(
                "Layout region uses undeclared content field(s): {}".format(
                    ", ".join(sorted(undeclared))
                )
            )
        required_bindings = {
            field_name
            for region in regions
            for field_name in region.required_content_fields
        }
        unbound_required = set(self.required_content_fields) - required_bindings
        if unbound_required:
            raise ValueError(
                "Required content fields lack layout regions: {}".format(
                    ", ".join(sorted(unbound_required))
                )
            )
        object.__setattr__(self, "layout_regions", regions)

    def _validated_density_range(self) -> Tuple[float, float]:
        values = tuple(self.density_range)
        if len(values) != 2 or any(
            isinstance(item, bool) or not isinstance(item, (int, float))
            for item in values
        ):
            raise ValueError("density_range must contain two numbers.")
        minimum, maximum = (float(item) for item in values)
        if not all(math.isfinite(item) for item in (minimum, maximum)):
            raise ValueError("density_range cannot contain non-finite numbers.")
        if minimum < 0 or maximum > 1 or minimum > maximum:
            raise ValueError("density_range must be ordered within 0 and 1.")
        return (minimum, maximum)

    @property
    def sha256(self) -> str:
        payload = json.dumps(
            self.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "TemplateManifest":
        fields = (
            "schema_version",
            "template_id",
            "template_type",
            "page_role",
            "semantic_purpose",
            "composition_variant",
            "maturity",
            "supported_product_families",
            "supported_niches",
            "supported_formats",
            "required_content_fields",
            "optional_content_fields",
            "layout_regions",
            "typographic_roles",
            "density_range",
            "required_asset_ids",
            "allowed_asset_purposes",
            "navigation_anchors",
            "known_failure_conditions",
            "qa_policy_id",
            "validated_reference_patterns",
            "compatible_design_profiles",
            "compatible_mockups",
            "compatible_campaign_slides",
        )
        _closed_fields(data, fields, "template manifest")
        return cls(
            schema_version=data["schema_version"],
            template_id=data["template_id"],
            template_type=data["template_type"],
            page_role=data["page_role"],
            semantic_purpose=data["semantic_purpose"],
            composition_variant=data["composition_variant"],
            maturity=TemplateMaturity(data["maturity"]),
            supported_product_families=_array_tuple(
                data["supported_product_families"], "supported_product_families"
            ),
            supported_niches=_array_tuple(data["supported_niches"], "supported_niches"),
            supported_formats=_array_tuple(
                data["supported_formats"], "supported_formats"
            ),
            required_content_fields=_array_tuple(
                data["required_content_fields"], "required_content_fields"
            ),
            optional_content_fields=_array_tuple(
                data["optional_content_fields"], "optional_content_fields"
            ),
            layout_regions=tuple(
                LayoutRegion.from_dict(item)
                for item in _array_tuple(data["layout_regions"], "layout_regions")
            ),
            typographic_roles=_array_tuple(data["typographic_roles"], "typographic_roles"),
            density_range=_array_tuple(data["density_range"], "density_range"),
            required_asset_ids=_array_tuple(data["required_asset_ids"], "required_asset_ids"),
            allowed_asset_purposes=_array_tuple(
                data["allowed_asset_purposes"], "allowed_asset_purposes"
            ),
            navigation_anchors=_array_tuple(data["navigation_anchors"], "navigation_anchors"),
            known_failure_conditions=_array_tuple(
                data["known_failure_conditions"], "known_failure_conditions"
            ),
            qa_policy_id=data["qa_policy_id"],
            validated_reference_patterns=_array_tuple(
                data["validated_reference_patterns"], "validated_reference_patterns"
            ),
            compatible_design_profiles=_array_tuple(
                data["compatible_design_profiles"], "compatible_design_profiles"
            ),
            compatible_mockups=_array_tuple(data["compatible_mockups"], "compatible_mockups"),
            compatible_campaign_slides=_array_tuple(
                data["compatible_campaign_slides"], "compatible_campaign_slides"
            ),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "template_id": self.template_id,
            "template_type": self.template_type,
            "page_role": self.page_role,
            "semantic_purpose": self.semantic_purpose,
            "composition_variant": self.composition_variant,
            "maturity": self.maturity.value,
            "supported_product_families": list(self.supported_product_families),
            "supported_niches": list(self.supported_niches),
            "supported_formats": list(self.supported_formats),
            "required_content_fields": list(self.required_content_fields),
            "optional_content_fields": list(self.optional_content_fields),
            "layout_regions": [item.to_dict() for item in self.layout_regions],
            "typographic_roles": list(self.typographic_roles),
            "density_range": list(self.density_range),
            "required_asset_ids": list(self.required_asset_ids),
            "allowed_asset_purposes": list(self.allowed_asset_purposes),
            "navigation_anchors": list(self.navigation_anchors),
            "known_failure_conditions": list(self.known_failure_conditions),
            "qa_policy_id": self.qa_policy_id,
            "validated_reference_patterns": list(self.validated_reference_patterns),
            "compatible_design_profiles": list(self.compatible_design_profiles),
            "compatible_mockups": list(self.compatible_mockups),
            "compatible_campaign_slides": list(self.compatible_campaign_slides),
        }


__all__ = (
    "LayoutRegion",
    "SUPPORTED_FORMAT_IDS",
    "TEMPLATE_SCHEMA_VERSION",
    "TemplateManifest",
    "TemplateMaturity",
)
