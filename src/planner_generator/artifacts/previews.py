"""Resolve exact canonical preview rasters without surrogate rendering."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, List, Protocol


class CanonicalPreviewRecord(Protocol):
    kind: object
    relative_path: str


def canonical_preview_paths(
    records: Iterable[CanonicalPreviewRecord], run_root: str | Path
) -> List[Path]:
    base = Path(run_root).resolve()
    paths: List[Path] = []
    for record in records:
        if str(getattr(record, "kind", "")) not in {"canonical_preview", "ArtifactKind.CANONICAL_PREVIEW"}:
            continue
        candidate = (base / record.relative_path).resolve()
        try:
            candidate.relative_to(base)
        except ValueError as exc:
            raise ValueError("Preview record escapes canonical run root: {}".format(candidate)) from exc
        if not candidate.exists():
            raise FileNotFoundError("Canonical preview is missing: {}".format(candidate))
        paths.append(candidate)
    return paths
