from __future__ import annotations

import json
from pathlib import Path
from typing import Mapping, Union

from planner_generator.product_specification.models import ProductSpecification


PathLike = Union[str, Path]
MAX_SPECIFICATION_BYTES = 5 * 1024 * 1024


def _reject_non_finite_constant(value: str) -> None:
    raise ValueError("Product specification JSON contains non-finite constant '{}'.".format(value))


def product_specification_from_json(content: str) -> ProductSpecification:
    if not isinstance(content, str):
        raise TypeError("Product specification JSON must be text.")
    if len(content.encode("utf-8")) > MAX_SPECIFICATION_BYTES:
        raise ValueError(
            "Product specification JSON exceeds the {} byte limit.".format(
                MAX_SPECIFICATION_BYTES
            )
        )
    payload = json.loads(content, parse_constant=_reject_non_finite_constant)
    if not isinstance(payload, Mapping):
        raise ValueError("Product specification JSON root must be an object.")
    return ProductSpecification.from_dict(payload)


def load_product_specification(path: PathLike) -> ProductSpecification:
    source_path = Path(path)
    if source_path.stat().st_size > MAX_SPECIFICATION_BYTES:
        raise ValueError(
            "Product specification JSON exceeds the {} byte limit.".format(
                MAX_SPECIFICATION_BYTES
            )
        )
    return product_specification_from_json(source_path.read_text(encoding="utf-8"))


__all__ = ["load_product_specification", "product_specification_from_json"]
