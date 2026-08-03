from __future__ import annotations

from pathlib import Path
from typing import Iterable, List


class SurrogatePreviewDisabledError(RuntimeError):
    """Raised when legacy code attempts to redraw a product preview."""


def write_product_page_previews(*args, **kwargs) -> List[Path]:
    """Reject legacy surrogate previews.

    Product previews are now registered only when they are exact page rasters
    from a canonical PDF emitted by the product compiler.
    """

    raise SurrogatePreviewDisabledError(
        "Surrogate preview generation is disabled; rasterize an exact page from the canonical PDF."
    )


def canonical_preview_paths(records: Iterable[object], run_root: str | Path) -> List[Path]:
    """Resolve canonical preview records without drawing replacement imagery."""

    base = Path(run_root).resolve()
    paths: List[Path] = []
    for record in records:
        if str(getattr(record, "kind", "")) not in {"canonical_preview", "ArtifactKind.CANONICAL_PREVIEW"}:
            continue
        candidate = (base / str(record.relative_path)).resolve()
        try:
            candidate.relative_to(base)
        except ValueError as exc:
            raise ValueError(f"Preview record escapes canonical run root: {candidate}") from exc
        if not candidate.exists():
            raise FileNotFoundError(f"Canonical preview is missing: {candidate}")
        paths.append(candidate)
    return paths
