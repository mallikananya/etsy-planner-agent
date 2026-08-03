"""Data-driven authoritative reference corpus."""

from .errors import ReferenceValidationError
from .loader import load_reference_corpus
from .models import (
    AccessStatus,
    CampaignObservation,
    ImageEvidence,
    ProductObservation,
    ReferenceCorpus,
    ReferenceRecord,
    ReferenceSource,
    RetrievalEvidence,
    SourceKind,
)
from .validation import (
    REQUIRED_REFERENCE_DOCS,
    extract_reference_ids,
    validate_reference_corpus,
    validate_reference_documentation,
    validate_reference_matrix,
)
from .registry import (
    ReferenceRegistry,
    load_reference_registry,
    validate_generated_reference_documents,
    validate_registry_matches_corpus,
)

__all__ = [
    "REQUIRED_REFERENCE_DOCS",
    "AccessStatus",
    "CampaignObservation",
    "ImageEvidence",
    "ProductObservation",
    "ReferenceCorpus",
    "ReferenceRecord",
    "ReferenceRegistry",
    "ReferenceSource",
    "ReferenceValidationError",
    "RetrievalEvidence",
    "SourceKind",
    "extract_reference_ids",
    "load_reference_corpus",
    "load_reference_registry",
    "validate_generated_reference_documents",
    "validate_reference_corpus",
    "validate_reference_documentation",
    "validate_reference_matrix",
    "validate_registry_matches_corpus",
]
