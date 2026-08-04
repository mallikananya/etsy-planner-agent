"""Strict, bounded JSON validation shared by creative configuration."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping, Sequence, Tuple


MAX_CONFIGURATION_BYTES = 1_048_576
MAX_COLLECTION_ITEMS = 512
MAX_NESTING_DEPTH = 12
MAX_STRING_CHARS = 4_096
_IDENTIFIER = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")


def require_identifier(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError(
            "{} must be a lowercase path-safe identifier.".format(field_name)
        )
    return value


def require_text(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("{} must be a non-empty string.".format(field_name))
    normalized = value.strip()
    if len(normalized) > MAX_STRING_CHARS:
        raise ValueError("{} exceeds the string limit.".format(field_name))
    return normalized


def require_closed_fields(
    data: Mapping[str, Any], fields: Sequence[str], label: str
) -> None:
    if not isinstance(data, Mapping):
        raise TypeError("{} must be a mapping.".format(label))
    expected = set(fields)
    missing = sorted(expected.difference(data))
    unknown = sorted(set(data).difference(expected))
    if missing:
        raise ValueError("{} is missing fields: {}".format(label, ", ".join(missing)))
    if unknown:
        raise ValueError("{} contains unknown fields: {}".format(label, ", ".join(unknown)))


def string_tuple(
    values: Iterable[object], field_name: str, *, allow_empty: bool = False
) -> Tuple[str, ...]:
    if isinstance(values, (str, bytes)):
        raise TypeError("{} must be an array.".format(field_name))
    normalized = tuple(require_text(value, field_name) for value in values)
    if not normalized and not allow_empty:
        raise ValueError("{} cannot be empty.".format(field_name))
    if len(normalized) > MAX_COLLECTION_ITEMS:
        raise ValueError("{} exceeds the collection limit.".format(field_name))
    if len(set(normalized)) != len(normalized):
        raise ValueError("{} cannot contain duplicates.".format(field_name))
    return normalized


def load_bounded_json(path: str | Path) -> Dict[str, Any]:
    source = Path(path)
    if source.is_symlink():
        raise ValueError("Configuration paths cannot be symlinks.")
    if not source.is_file():
        raise FileNotFoundError(source)
    raw = source.read_bytes()
    if len(raw) > MAX_CONFIGURATION_BYTES:
        raise ValueError(
            "Configuration exceeds the {}-byte limit.".format(
                MAX_CONFIGURATION_BYTES
            )
        )
    try:
        payload = json.loads(
            raw.decode("utf-8"), object_pairs_hook=_reject_duplicate_keys
        )
    except UnicodeDecodeError as exc:
        raise ValueError("Configuration must be UTF-8 JSON.") from exc
    except json.JSONDecodeError as exc:
        raise ValueError("Configuration must be valid JSON: {}".format(exc)) from exc
    if not isinstance(payload, dict):
        raise TypeError("Configuration root must be a mapping.")
    _validate_shape(payload, depth=0)
    return payload


def _reject_duplicate_keys(pairs: Sequence[Tuple[str, Any]]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key '{}'.".format(key))
        result[key] = value
    return result


def _validate_shape(value: Any, depth: int) -> None:
    if depth > MAX_NESTING_DEPTH:
        raise ValueError("Configuration exceeds the nesting limit.")
    if isinstance(value, str):
        if len(value) > MAX_STRING_CHARS:
            raise ValueError("Configuration string exceeds the string limit.")
        return
    if isinstance(value, Mapping):
        if len(value) > MAX_COLLECTION_ITEMS:
            raise ValueError("Configuration mapping exceeds the collection limit.")
        for key, item in value.items():
            if not isinstance(key, str) or len(key) > MAX_STRING_CHARS:
                raise ValueError("Configuration keys must be bounded strings.")
            _validate_shape(item, depth + 1)
        return
    if isinstance(value, list):
        if len(value) > MAX_COLLECTION_ITEMS:
            raise ValueError("Configuration array exceeds the collection limit.")
        for item in value:
            _validate_shape(item, depth + 1)
        return
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Configuration numbers must be finite.")
    if value is not None and not isinstance(value, (bool, int, float)):
        raise TypeError("Configuration contains a non-JSON value.")
