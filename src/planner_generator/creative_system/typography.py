"""Typography roles using deterministic built-in/generic font tokens."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Dict, Mapping, Tuple

from .validation import require_closed_fields, require_identifier, require_text


REQUIRED_TYPOGRAPHY_ROLES = (
    "product_title",
    "page_title",
    "section_label",
    "body",
    "annotation",
)


@dataclass(frozen=True)
class TypographyRole:
    font_token: str
    fallback_font: str
    weight: int
    min_size_pt: float
    max_size_pt: float

    def __post_init__(self) -> None:
        require_identifier(self.font_token, "font_token")
        if not self.font_token.startswith("builtin."):
            raise ValueError("font_token must identify a deterministic built-in font.")
        object.__setattr__(
            self, "fallback_font", require_text(self.fallback_font, "fallback_font")
        )
        if (
            isinstance(self.weight, bool)
            or not isinstance(self.weight, int)
            or self.weight not in range(100, 1000, 100)
        ):
            raise ValueError("Typography weight must be 100 through 900 in steps of 100.")
        minimum = _positive_number(self.min_size_pt, "min_size_pt")
        maximum = _positive_number(self.max_size_pt, "max_size_pt")
        if minimum > maximum:
            raise ValueError("Typography min_size_pt cannot exceed max_size_pt.")
        object.__setattr__(self, "min_size_pt", minimum)
        object.__setattr__(self, "max_size_pt", maximum)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "TypographyRole":
        fields = (
            "font_token",
            "fallback_font",
            "weight",
            "min_size_pt",
            "max_size_pt",
        )
        require_closed_fields(data, fields, "typography role")
        return cls(**{field_name: data[field_name] for field_name in fields})

    def to_dict(self) -> Dict[str, Any]:
        return {
            "font_token": self.font_token,
            "fallback_font": self.fallback_font,
            "weight": self.weight,
            "min_size_pt": self.min_size_pt,
            "max_size_pt": self.max_size_pt,
        }


@dataclass(frozen=True)
class TypographySystem:
    roles: Mapping[str, TypographyRole]

    def __post_init__(self) -> None:
        roles = dict(self.roles)
        if set(roles) != set(REQUIRED_TYPOGRAPHY_ROLES):
            raise ValueError(
                "Typography roles must be exactly: {}.".format(
                    ", ".join(REQUIRED_TYPOGRAPHY_ROLES)
                )
            )
        if any(not isinstance(role, TypographyRole) for role in roles.values()):
            raise TypeError("Typography roles must be TypographyRole values.")
        object.__setattr__(
            self, "roles", MappingProxyType(dict(sorted(roles.items())))
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "TypographySystem":
        require_closed_fields(data, ("roles",), "typography")
        raw_roles = data["roles"]
        if not isinstance(raw_roles, Mapping):
            raise TypeError("typography roles must be a mapping.")
        return cls(
            {
                role_id: TypographyRole.from_dict(value)
                for role_id, value in raw_roles.items()
            }
        )

    @property
    def font_tokens(self) -> Tuple[str, ...]:
        return tuple(sorted({role.font_token for role in self.roles.values()}))

    def role(self, role_id: str) -> TypographyRole:
        try:
            return self.roles[role_id]
        except KeyError as exc:
            raise KeyError("Unknown typography role '{}'.".format(role_id)) from exc

    def to_dict(self) -> Dict[str, Any]:
        return {
            "roles": {
                role_id: role.to_dict() for role_id, role in self.roles.items()
            }
        }


def _positive_number(value: object, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("{} must be a number.".format(field_name))
    normalized = float(value)
    if not 0 < normalized <= 144:
        raise ValueError("{} must be greater than zero and at most 144.".format(field_name))
    return normalized
