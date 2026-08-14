"""Validation across the reference data and its human-readable documentation."""

from __future__ import annotations

import re
from pathlib import Path
from typing import FrozenSet, Tuple

from .errors import ReferenceValidationError
from .models import ReferenceCorpus


REQUIRED_REFERENCE_DOCS: Tuple[str, ...] = (
    "reference_corpus.md",
    "reference_matrix.md",
    "commercial_patterns.md",
    "atelier_aurelia_quality_standard.md",
)
_REFERENCE_TAG = re.compile(r"\[ref:([A-Za-z0-9._-]+)\]")


def extract_reference_ids(text: str) -> FrozenSet[str]:
    """Return explicit ``[ref:source-id]`` citations from Markdown text."""

    return frozenset(_REFERENCE_TAG.findall(text))


def validate_reference_matrix(corpus: ReferenceCorpus, matrix_path: Path) -> None:
    """Require a nonempty matrix whose explicit citations all resolve."""

    path = Path(matrix_path)
    text = _read_nonempty(path)
    cited_ids = extract_reference_ids(text)
    if not cited_ids:
        raise ReferenceValidationError(
            f"Reference matrix '{path.name}' must contain at least one [ref:source-id] citation"
        )
    unknown = sorted(cited_ids.difference(corpus.source_ids))
    if unknown:
        raise ReferenceValidationError(
            f"Reference matrix contains unknown source IDs: {', '.join(unknown)}"
        )


def validate_reference_documentation(
    corpus: ReferenceCorpus, docs_directory: Path
) -> None:
    """Validate required docs and matrix referential integrity."""

    docs_path = Path(docs_directory)
    for filename in REQUIRED_REFERENCE_DOCS:
        _read_nonempty(docs_path / filename)
    validate_reference_matrix(corpus, docs_path / "reference_matrix.md")


def validate_reference_corpus(corpus: ReferenceCorpus) -> None:
    """Re-run corpus-wide invariants for callers receiving a constructed model."""

    # Reconstructing through the immutable model applies the complete set of
    # source, uniqueness, URL, and version checks without maintaining a second
    # validation implementation.
    ReferenceCorpus.from_dict(corpus.to_dict())


def _read_nonempty(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise ReferenceValidationError(
            f"Unable to read required reference doc '{path.name}': {error}"
        ) from error
    if not text.strip():
        raise ReferenceValidationError(f"Required reference doc '{path.name}' is empty")
    return text
