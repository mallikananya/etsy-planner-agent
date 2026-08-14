from __future__ import annotations

import math
import re
from pathlib import PurePosixPath
from types import MappingProxyType
from typing import Any, Iterable, Mapping, Sequence, Tuple, TYPE_CHECKING

from planner_generator.product_specification.claims import (
    CLAIM_CAPABILITY_REQUIREMENTS,
    SUPPORTED_CAPABILITIES,
    SUPPORTED_CLAIM_IDS,
)

if TYPE_CHECKING:
    from planner_generator.product_specification.models import ProductSpecification


IDENTIFIER_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
MEDIA_TYPE_PATTERN = re.compile(r"^[a-z0-9][a-z0-9!#$&^_.+-]*/[a-z0-9][a-z0-9!#$&^_.+-]*$")
_AMBIGUOUS_LICENSE_PATTERN = re.compile(
    r"(?:\b(?:ambiguous|either|noassertion|or|tbd|unknown|unspecified|various)\b|\|)",
    flags=re.IGNORECASE,
)
APPROVED_LICENSE_IDENTIFIERS = frozenset(
    {
        "Apache-2.0",
        "BSD-2-Clause",
        "BSD-3-Clause",
        "CC-BY-4.0",
        "CC0-1.0",
        "MIT",
        "OFL-1.1",
        "generated",
        "owned",
        "proprietary",
    }
)


def validate_identifier(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not IDENTIFIER_PATTERN.fullmatch(value):
        raise ValueError(
            "{} must match {} (lowercase, path-safe, at most 64 characters).".format(
                field_name, IDENTIFIER_PATTERN.pattern
            )
        )
    return value


def validate_sha256(value: str, field_name: str = "sha256") -> str:
    if not isinstance(value, str) or not SHA256_PATTERN.fullmatch(value):
        raise ValueError("{} must be exactly 64 lowercase hexadecimal characters.".format(field_name))
    return value


def validate_media_type(value: str, field_name: str = "media_type") -> str:
    if not isinstance(value, str) or not MEDIA_TYPE_PATTERN.fullmatch(value):
        raise ValueError("{} must be a valid lowercase media type.".format(field_name))
    return value


def validate_license(value: str, field_name: str = "license") -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("{} must be explicitly provided for every asset.".format(field_name))
    normalized = value.strip()
    if _AMBIGUOUS_LICENSE_PATTERN.search(normalized):
        raise ValueError("{} is ambiguous; provide one exact license identifier.".format(field_name))
    if normalized not in APPROVED_LICENSE_IDENTIFIERS:
        raise ValueError(
            "{} is not an approved Phase 1 license identifier.".format(field_name)
        )
    return normalized


def validate_relative_path(value: str, field_name: str = "relative_path") -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError("{} must be a non-empty POSIX relative path.".format(field_name))
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("{} must stay within the product run directory.".format(field_name))
    return path.as_posix()


def validate_capabilities(values: Sequence[str]) -> None:
    if any(not isinstance(value, str) for value in values):
        raise TypeError("Every capability must be a string identifier.")
    unsupported = sorted(set(values) - SUPPORTED_CAPABILITIES)
    if unsupported:
        raise ValueError("Unsupported capability: {}".format(", ".join(unsupported)))


def validate_requested_claim_ids(values: Sequence[str]) -> None:
    if any(not isinstance(value, str) for value in values):
        raise TypeError("Every requested claim id must be a string identifier.")
    unsupported = sorted(set(values) - SUPPORTED_CLAIM_IDS)
    if unsupported:
        raise ValueError("Unsupported claim: {}".format(", ".join(unsupported)))


def validate_claim_capability_support(
    claim_ids: Sequence[str], capabilities: Sequence[str]
) -> None:
    declared = frozenset(capabilities)
    for claim_id in claim_ids:
        alternatives = CLAIM_CAPABILITY_REQUIREMENTS.get(claim_id)
        if alternatives and declared.isdisjoint(alternatives):
            raise ValueError(
                "Claim '{}' requires a supported capability: {}.".format(
                    claim_id, ", ".join(alternatives)
                )
            )


def validate_product_specification(specification: "ProductSpecification") -> None:
    """Revalidate a specification at a system boundary without mutating it."""

    from planner_generator.product_specification.models import ProductSpecification

    if not isinstance(specification, ProductSpecification):
        raise TypeError("specification must be a ProductSpecification.")
    ProductSpecification.from_dict(specification.to_dict())


def freeze_json(value: Any, field_name: str = "value") -> Any:
    """Return a recursively immutable representation of JSON-compatible data."""

    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("{} cannot contain NaN or infinity.".format(field_name))
        return value
    if isinstance(value, Mapping):
        frozen = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError("{} mapping keys must be strings.".format(field_name))
            frozen[key] = freeze_json(item, "{}.{}".format(field_name, key))
        return MappingProxyType(frozen)
    if isinstance(value, (list, tuple)):
        return tuple(freeze_json(item, field_name) for item in value)
    raise TypeError("{} contains non-JSON value {!r}.".format(field_name, value))


def thaw_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: thaw_json(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [thaw_json(item) for item in value]
    return value


def duplicate_values(values: Iterable[Any]) -> Tuple[Any, ...]:
    seen = set()
    duplicates = []
    for value in values:
        if value in seen and value not in duplicates:
            duplicates.append(value)
        seen.add(value)
    return tuple(duplicates)


def require_unique(values: Sequence[Any], label: str) -> None:
    duplicates = duplicate_values(values)
    if duplicates:
        raise ValueError("Duplicate {}: {}".format(label, ", ".join(str(value) for value in duplicates)))


def require_object_fields(
    data: Mapping[str, Any],
    required: Sequence[str],
    *,
    optional: Sequence[str] = (),
    label: str,
) -> None:
    """Enforce the same closed-object contract as JSON Schema additionalProperties=false."""

    if not isinstance(data, Mapping):
        raise TypeError("{} must be a mapping.".format(label))
    actual = set(data.keys())
    required_fields = set(required)
    missing = required_fields - actual
    if missing:
        raise ValueError(
            "Missing {} field(s): {}".format(label, ", ".join(sorted(str(item) for item in missing)))
        )
    unexpected = actual - required_fields - set(optional)
    if unexpected:
        raise ValueError(
            "Unexpected {} field(s): {}".format(
                label, ", ".join(sorted(str(item) for item in unexpected))
            )
        )
