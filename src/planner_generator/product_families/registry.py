from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

from planner_generator.product_families.models import ProductFamily


MAX_CONFIG_FILE_BYTES = 256 * 1024
MAX_CONFIG_FILES = 100
MAX_JSON_DEPTH = 12
MAX_COLLECTION_ITEMS = 1_000
MAX_SCALAR_CHARS = 16_384


def _reject_symlink_components(path: Path) -> None:
    current = path
    while True:
        if current.is_symlink():
            raise ValueError("Configuration paths cannot contain symlinks.")
        if current == current.parent:
            return
        current = current.parent


def _reject_duplicate_keys(pairs: Sequence[Tuple[str, Any]]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key '{}'.".format(key))
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError("Non-finite JSON number '{}' is not supported.".format(value))


def _validate_shape(value: Any, depth: int = 0) -> None:
    if depth > MAX_JSON_DEPTH:
        raise ValueError("JSON nesting exceeds the {} level limit.".format(MAX_JSON_DEPTH))
    if isinstance(value, Mapping):
        if len(value) > MAX_COLLECTION_ITEMS:
            raise ValueError("JSON object exceeds the item limit.")
        for key, item in value.items():
            if not isinstance(key, str) or len(key) > MAX_SCALAR_CHARS:
                raise ValueError("JSON object keys must be bounded strings.")
            _validate_shape(item, depth + 1)
        return
    if isinstance(value, list):
        if len(value) > MAX_COLLECTION_ITEMS:
            raise ValueError("JSON array exceeds the item limit.")
        for item in value:
            _validate_shape(item, depth + 1)
        return
    if isinstance(value, str) and len(value) > MAX_SCALAR_CHARS:
        raise ValueError("JSON string exceeds the character limit.")
    if value is not None and not isinstance(value, (str, bool, int, float)):
        raise TypeError("JSON contains an unsupported value.")


def load_bounded_json_object(path: str | Path) -> Mapping[str, Any]:
    source = Path(path)
    _reject_symlink_components(source)
    if not source.is_file():
        raise FileNotFoundError(source)
    if source.stat().st_size > MAX_CONFIG_FILE_BYTES:
        raise ValueError("Configuration file exceeds the size limit.")
    try:
        text = source.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise ValueError("Configuration must contain UTF-8 JSON.") from error
    try:
        value = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_constant,
        )
    except json.JSONDecodeError as error:
        raise ValueError("Configuration must contain valid JSON.") from error
    if not isinstance(value, Mapping):
        raise TypeError("Configuration root must be a JSON object.")
    _validate_shape(value)
    return value


@dataclass(frozen=True)
class ProductFamilyRegistry:
    families: Tuple[ProductFamily, ...]

    def __post_init__(self) -> None:
        families = tuple(self.families)
        if any(not isinstance(item, ProductFamily) for item in families):
            raise TypeError("Product family registry contains a non-family value.")
        identifiers = [item.family_id for item in families]
        if len(set(identifiers)) != len(identifiers):
            duplicates = sorted(item for item in set(identifiers) if identifiers.count(item) > 1)
            raise ValueError("Duplicate family_id: {}.".format(", ".join(duplicates)))
        object.__setattr__(self, "families", tuple(sorted(families, key=lambda item: item.family_id)))

    @property
    def family_ids(self) -> Tuple[str, ...]:
        return tuple(item.family_id for item in self.families)

    def get(self, family_id: str) -> Optional[ProductFamily]:
        return next((item for item in self.families if item.family_id == family_id), None)

    def require(self, family_id: str) -> ProductFamily:
        result = self.get(family_id)
        if result is None:
            raise KeyError("Unknown product family '{}'.".format(family_id))
        return result


def load_product_family_registry(directory: str | Path) -> ProductFamilyRegistry:
    root = Path(directory)
    _reject_symlink_components(root)
    if not root.is_dir():
        raise FileNotFoundError(root)
    paths = tuple(sorted(root.glob("*.json"), key=lambda item: item.name))
    if not paths:
        raise ValueError("Product family registry directory contains no JSON files.")
    if len(paths) > MAX_CONFIG_FILES:
        raise ValueError("Product family registry exceeds the file-count limit.")
    families = []
    for path in paths:
        family = ProductFamily.from_dict(load_bounded_json_object(path))
        if path.stem != family.family_id:
            raise ValueError(
                "Product family filename '{}' must match family_id '{}'.".format(
                    path.stem, family.family_id
                )
            )
        families.append(family)
    return ProductFamilyRegistry(tuple(families))


__all__ = (
    "ProductFamilyRegistry",
    "load_bounded_json_object",
    "load_product_family_registry",
)
