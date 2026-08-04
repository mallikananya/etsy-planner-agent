from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List

from planner_generator.exports.bundle_exporter import LegacyGenerationDisabledError


@dataclass(frozen=True)
class ProductGeneratorResult:
    product_manifest_path: Path
    primary_customer_files: List[Path]
    individual_page_files: List[Path]
    product_preview_files: List[Path]
    cover_png_files: List[Path]
    zip_path: Path
    generated_files: List[Path]


def generate_product(*args, **kwargs) -> ProductGeneratorResult:
    """Block the hard-coded inventory pipeline; it is not an active Phase 1 path."""

    raise LegacyGenerationDisabledError(
        "The hard-coded product generator is disabled; use the canonical product compiler."
    )
