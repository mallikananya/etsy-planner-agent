from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List


class LegacyGenerationDisabledError(RuntimeError):
    pass


@dataclass(frozen=True)
class BundleExportResult:
    """Compatibility shape retained for consumers reading historical manifests."""

    bundle_id: str
    output_dir: Path
    manifest_path: Path
    generated_files: List[Path]


def export_bundle(*args, **kwargs) -> BundleExportResult:
    """Block the former market/listing/product orchestration path in Phase 1."""

    raise LegacyGenerationDisabledError(
        "Legacy bundle generation is disabled in Phase 1. Adapt inputs to a ProductSpecification "
        "and use planner_generator.product_compiler.compile_product."
    )
