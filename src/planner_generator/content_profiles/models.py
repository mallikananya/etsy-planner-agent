from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, Mapping, Sequence, Tuple


_IDENTIFIER = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")
MAX_TEXT_CHARS = 1_000
MAX_FIELD_ITEMS = 200


def _closed_fields(data: Mapping[str, Any], fields: Sequence[str]) -> None:
    if not isinstance(data, Mapping):
        raise TypeError("content profile must be a mapping.")
    expected = set(fields)
    actual = set(data)
    missing = expected - actual
    unexpected = actual - expected
    if missing:
        raise ValueError("Missing content profile field(s): {}".format(", ".join(sorted(missing))))
    if unexpected:
        raise ValueError(
            "Unexpected content profile field(s): {}".format(", ".join(sorted(unexpected)))
        )


def _identifier(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError("{} must be a lowercase path-safe identifier.".format(field_name))
    return value


def _identifier_tuple(
    values: Sequence[str], field_name: str, *, required: bool = False
) -> Tuple[str, ...]:
    if isinstance(values, (str, bytes)) or not isinstance(values, (list, tuple)):
        raise TypeError("{} must be an array.".format(field_name))
    items = tuple(_identifier(item, field_name) for item in values)
    return _validated_tuple(items, field_name, required=required)


def _text(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("{} must not be empty.".format(field_name))
    if len(value) > MAX_TEXT_CHARS:
        raise ValueError("{} exceeds the character limit.".format(field_name))
    return value


def _text_tuple(
    values: Sequence[str], field_name: str, *, required: bool = False
) -> Tuple[str, ...]:
    if isinstance(values, (str, bytes)) or not isinstance(values, (list, tuple)):
        raise TypeError("{} must be an array.".format(field_name))
    items = tuple(_text(item, field_name) for item in values)
    return _validated_tuple(items, field_name, required=required)


def _validated_tuple(
    items: Tuple[str, ...], field_name: str, *, required: bool
) -> Tuple[str, ...]:
    if required and not items:
        raise ValueError("{} must include at least one value.".format(field_name))
    if len(items) > MAX_FIELD_ITEMS:
        raise ValueError("{} exceeds the {} item limit.".format(field_name, MAX_FIELD_ITEMS))
    if len(set(items)) != len(items):
        raise ValueError("{} contains a duplicate value.".format(field_name))
    return items


@dataclass(frozen=True)
class ContentProfile:
    niche_id: str
    target_buyer: str
    functional_job: str
    compatible_product_families: Tuple[str, ...]
    required_page_roles: Tuple[str, ...]
    optional_page_roles: Tuple[str, ...]
    common_use_cases: Tuple[str, ...]
    content_vocabulary: Tuple[str, ...]
    buyer_objections: Tuple[str, ...]
    buyer_priorities: Tuple[str, ...]
    useful_variants: Tuple[str, ...]
    unsupported_claims: Tuple[str, ...]
    reference_patterns: Tuple[str, ...]

    def __post_init__(self) -> None:
        _identifier(self.niche_id, "niche_id")
        _text(self.target_buyer, "target_buyer")
        _text(self.functional_job, "functional_job")
        object.__setattr__(
            self,
            "compatible_product_families",
            _identifier_tuple(
                self.compatible_product_families,
                "compatible product families",
                required=True,
            ),
        )
        required_roles = _identifier_tuple(
            self.required_page_roles, "required page roles", required=True
        )
        optional_roles = _identifier_tuple(self.optional_page_roles, "optional page roles")
        overlap = sorted(set(required_roles).intersection(optional_roles))
        if overlap:
            raise ValueError(
                "Page roles cannot be both required and optional: {}.".format(", ".join(overlap))
            )
        object.__setattr__(self, "required_page_roles", required_roles)
        object.__setattr__(self, "optional_page_roles", optional_roles)
        for field_name in (
            "common_use_cases",
            "content_vocabulary",
            "buyer_objections",
            "buyer_priorities",
        ):
            object.__setattr__(
                self,
                field_name,
                _text_tuple(getattr(self, field_name), field_name, required=True),
            )
        for field_name in ("useful_variants", "unsupported_claims", "reference_patterns"):
            object.__setattr__(
                self,
                field_name,
                _identifier_tuple(getattr(self, field_name), field_name, required=True),
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ContentProfile":
        fields = (
            "niche_id",
            "target_buyer",
            "functional_job",
            "compatible_product_families",
            "required_page_roles",
            "optional_page_roles",
            "common_use_cases",
            "content_vocabulary",
            "buyer_objections",
            "buyer_priorities",
            "useful_variants",
            "unsupported_claims",
            "reference_patterns",
        )
        _closed_fields(data, fields)
        return cls(
            niche_id=data["niche_id"],
            target_buyer=data["target_buyer"],
            functional_job=data["functional_job"],
            compatible_product_families=data["compatible_product_families"],
            required_page_roles=data["required_page_roles"],
            optional_page_roles=data["optional_page_roles"],
            common_use_cases=data["common_use_cases"],
            content_vocabulary=data["content_vocabulary"],
            buyer_objections=data["buyer_objections"],
            buyer_priorities=data["buyer_priorities"],
            useful_variants=data["useful_variants"],
            unsupported_claims=data["unsupported_claims"],
            reference_patterns=data["reference_patterns"],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "niche_id": self.niche_id,
            "target_buyer": self.target_buyer,
            "functional_job": self.functional_job,
            "compatible_product_families": list(self.compatible_product_families),
            "required_page_roles": list(self.required_page_roles),
            "optional_page_roles": list(self.optional_page_roles),
            "common_use_cases": list(self.common_use_cases),
            "content_vocabulary": list(self.content_vocabulary),
            "buyer_objections": list(self.buyer_objections),
            "buyer_priorities": list(self.buyer_priorities),
            "useful_variants": list(self.useful_variants),
            "unsupported_claims": list(self.unsupported_claims),
            "reference_patterns": list(self.reference_patterns),
        }


__all__ = ("ContentProfile",)
