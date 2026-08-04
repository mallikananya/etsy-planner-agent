from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Mapping, Sequence, Tuple


_IDENTIFIER = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")
_AESTHETIC_TOKENS = frozenset(
    {
        "aesthetic",
        "beige",
        "color",
        "colour",
        "editorial",
        "feminine",
        "font",
        "minimal",
        "ornament",
        "palette",
        "pastel",
        "pink",
        "typography",
    }
)
MAX_FIELD_ITEMS = 200


class NavigationExpectation(str, Enum):
    NONE = "none"
    OPTIONAL = "optional"
    REQUIRED = "required"


def _closed_fields(data: Mapping[str, Any], fields: Sequence[str], label: str) -> None:
    if not isinstance(data, Mapping):
        raise TypeError("{} must be a mapping.".format(label))
    expected = set(fields)
    actual = set(data)
    missing = expected - actual
    unexpected = actual - expected
    if missing:
        raise ValueError("Missing {} field(s): {}".format(label, ", ".join(sorted(missing))))
    if unexpected:
        raise ValueError(
            "Unexpected {} field(s): {}".format(label, ", ".join(sorted(unexpected)))
        )


def _identifier(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError("{} must be a lowercase path-safe identifier.".format(field_name))
    return value


def _reject_aesthetic_identifier(value: str, field_name: str) -> None:
    words = frozenset(value.replace("-", "_").replace(".", "_").split("_"))
    if words.intersection(_AESTHETIC_TOKENS):
        raise ValueError(
            "{} cannot contain aesthetic direction; product families define behavior only.".format(
                field_name
            )
        )


def _identifier_tuple(
    values: Sequence[str],
    field_name: str,
    *,
    required: bool = False,
    reject_aesthetics: bool = False,
) -> Tuple[str, ...]:
    if isinstance(values, (str, bytes)) or not isinstance(values, (list, tuple)):
        raise TypeError("{} must be an array.".format(field_name))
    items = tuple(_identifier(item, field_name) for item in values)
    if required and not items:
        raise ValueError("{} must include at least one value.".format(field_name))
    if len(items) > MAX_FIELD_ITEMS:
        raise ValueError("{} exceeds the {} item limit.".format(field_name, MAX_FIELD_ITEMS))
    if len(set(items)) != len(items):
        raise ValueError("{} contains a duplicate value.".format(field_name))
    if reject_aesthetics:
        for item in items:
            _reject_aesthetic_identifier(item, field_name)
    return items


@dataclass(frozen=True)
class ProductFamily:
    family_id: str
    date_hierarchy: Tuple[str, ...]
    calendar_relationships: Tuple[str, ...]
    navigation_expectation: NavigationExpectation
    required_page_roles: Tuple[str, ...]
    optional_page_roles: Tuple[str, ...]
    supported_format_ids: Tuple[str, ...]
    variant_rules: Tuple[str, ...]

    def __post_init__(self) -> None:
        _identifier(self.family_id, "family_id")
        _reject_aesthetic_identifier(self.family_id, "family_id")
        object.__setattr__(
            self,
            "date_hierarchy",
            _identifier_tuple(
                self.date_hierarchy,
                "date hierarchy",
                reject_aesthetics=True,
            ),
        )
        object.__setattr__(
            self,
            "calendar_relationships",
            _identifier_tuple(
                self.calendar_relationships,
                "calendar relationships",
                reject_aesthetics=True,
            ),
        )
        try:
            navigation = NavigationExpectation(self.navigation_expectation)
        except (TypeError, ValueError) as error:
            raise ValueError("navigation_expectation must be none, optional, or required.") from error
        object.__setattr__(self, "navigation_expectation", navigation)
        required_roles = _identifier_tuple(
            self.required_page_roles,
            "required page roles",
            required=True,
            reject_aesthetics=True,
        )
        optional_roles = _identifier_tuple(
            self.optional_page_roles,
            "optional page roles",
            reject_aesthetics=True,
        )
        overlap = sorted(set(required_roles).intersection(optional_roles))
        if overlap:
            raise ValueError(
                "Page roles cannot be both required and optional: {}.".format(", ".join(overlap))
            )
        object.__setattr__(self, "required_page_roles", required_roles)
        object.__setattr__(self, "optional_page_roles", optional_roles)
        object.__setattr__(
            self,
            "supported_format_ids",
            _identifier_tuple(
                self.supported_format_ids,
                "supported formats",
                required=True,
                reject_aesthetics=True,
            ),
        )
        object.__setattr__(
            self,
            "variant_rules",
            _identifier_tuple(
                self.variant_rules,
                "variant rules",
                required=True,
                reject_aesthetics=True,
            ),
        )

    @property
    def supported_page_roles(self) -> Tuple[str, ...]:
        return self.required_page_roles + self.optional_page_roles

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProductFamily":
        fields = (
            "family_id",
            "date_hierarchy",
            "calendar_relationships",
            "navigation_expectation",
            "required_page_roles",
            "optional_page_roles",
            "supported_format_ids",
            "variant_rules",
        )
        _closed_fields(data, fields, "product family")
        return cls(
            family_id=data["family_id"],
            date_hierarchy=data["date_hierarchy"],
            calendar_relationships=data["calendar_relationships"],
            navigation_expectation=data["navigation_expectation"],
            required_page_roles=data["required_page_roles"],
            optional_page_roles=data["optional_page_roles"],
            supported_format_ids=data["supported_format_ids"],
            variant_rules=data["variant_rules"],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "family_id": self.family_id,
            "date_hierarchy": list(self.date_hierarchy),
            "calendar_relationships": list(self.calendar_relationships),
            "navigation_expectation": self.navigation_expectation.value,
            "required_page_roles": list(self.required_page_roles),
            "optional_page_roles": list(self.optional_page_roles),
            "supported_format_ids": list(self.supported_format_ids),
            "variant_rules": list(self.variant_rules),
        }


__all__ = ("NavigationExpectation", "ProductFamily")
