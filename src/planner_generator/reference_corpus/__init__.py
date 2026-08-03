"""Data-driven authoritative reference corpus."""

from .errors import ReferenceValidationError
from .loader import load_reference_corpus
from .models import ReferenceCorpus, ReferenceSource
from .validation import (
    REQUIRED_REFERENCE_DOCS,
    extract_reference_ids,
    validate_reference_corpus,
    validate_reference_documentation,
    validate_reference_matrix,
)

__all__ = [
    "REQUIRED_REFERENCE_DOCS",
    "ReferenceCorpus",
    "ReferenceSource",
    "ReferenceValidationError",
    "extract_reference_ids",
    "load_reference_corpus",
    "validate_reference_corpus",
    "validate_reference_documentation",
    "validate_reference_matrix",
]
