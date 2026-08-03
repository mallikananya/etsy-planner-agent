from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List

from planner_generator.exports.bundle_exporter import LegacyGenerationDisabledError


@dataclass(frozen=True)
class ProductGenerationResult:
    primary_customer_files: List[Path]
    individual_page_files: List[Path]
    product_preview_files: List[Path]
    zip_path: Path
    generated_files: List[Path]


def generate_planner_product_files(*args, **kwargs) -> ProductGenerationResult:
    """Block the parallel legacy product-generation pipeline."""

    raise LegacyGenerationDisabledError(
        "Direct planner product generation is disabled; use the canonical product compiler."
    )
