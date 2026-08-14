"""Deterministic, path-confined reference snapshots for offline verification."""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
from typing import Mapping

from planner_generator.reference_corpus.models import AccessStatus, ReferenceCorpus

from . import RetrievedContent


MAX_SNAPSHOT_MAP_BYTES = 1_048_576


class SnapshotRetriever:
    """Read configured HTML snapshots without accepting arbitrary local paths."""

    def __init__(
        self,
        corpus: ReferenceCorpus,
        snapshot_map_path: str | Path,
        snapshot_root: str | Path,
    ) -> None:
        self._root = _safe_root(Path(snapshot_root))
        self._paths_by_url = _load_snapshot_map(
            corpus, Path(snapshot_map_path), self._root
        )

    def retrieve(
        self, url: str, *, max_bytes: int, max_images: int
    ) -> RetrievedContent:
        del max_images
        if url not in self._paths_by_url:
            raise ValueError("No configured snapshot exists for reference URL.")
        path = self._paths_by_url[url]
        if path.is_symlink() or not path.is_file():
            raise ValueError("Configured reference snapshot must be a regular file.")
        size = path.stat().st_size
        if size > max_bytes:
            raise ValueError("Configured reference snapshot exceeds the content limit.")
        content = path.read_bytes()
        if len(content) != size:
            raise ValueError("Configured reference snapshot changed while being read.")
        return RetrievedContent(
            access_status=AccessStatus.ACCESSIBLE,
            final_url=url,
            status_code=200,
            media_type="text/html",
            content=content,
            images=(),
            error=None,
        )


def _safe_root(root: Path) -> Path:
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Snapshot root must be a non-symlink directory.")
    return root.resolve(strict=True)


def _load_snapshot_map(
    corpus: ReferenceCorpus, path: Path, root: Path
) -> Mapping[str, Path]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Snapshot map must be a non-symlink regular file.")
    if path.stat().st_size > MAX_SNAPSHOT_MAP_BYTES:
        raise ValueError("Snapshot map exceeds the configured byte limit.")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Snapshot map must contain valid UTF-8 JSON.") from error
    if not isinstance(payload, dict) or any(
        not isinstance(key, str) or not isinstance(value, str)
        for key, value in payload.items()
    ):
        raise ValueError("Snapshot map must map source IDs to relative paths.")
    expected_ids = set(corpus.source_ids)
    actual_ids = set(payload)
    if actual_ids != expected_ids:
        missing = ", ".join(sorted(expected_ids - actual_ids)) or "none"
        unknown = ", ".join(sorted(actual_ids - expected_ids)) or "none"
        raise ValueError(
            "Snapshot map must exactly match configured sources "
            "(missing: {}; unknown: {}).".format(missing, unknown)
        )
    paths_by_url = {}
    for source in corpus.sources:
        raw_path = payload[source.source_id]
        if "\\" in raw_path:
            raise ValueError("Snapshot paths must use relative POSIX paths.")
        relative = PurePosixPath(raw_path)
        if relative.is_absolute() or any(
            part in {"", ".", ".."} for part in relative.parts
        ):
            raise ValueError("Snapshot path must be a confined relative path.")
        candidate = root.joinpath(*relative.parts)
        if candidate.is_symlink():
            raise ValueError("Snapshot paths cannot be symlinks.")
        try:
            resolved = candidate.resolve(strict=True)
            resolved.relative_to(root)
        except (FileNotFoundError, RuntimeError, ValueError) as error:
            raise ValueError("Snapshot path escapes its configured root.") from error
        if not resolved.is_file():
            raise ValueError("Snapshot path must identify a regular file.")
        paths_by_url[source.url] = resolved
    return paths_by_url


__all__ = ("MAX_SNAPSHOT_MAP_BYTES", "SnapshotRetriever")
