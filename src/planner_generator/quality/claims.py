"""Canonical public module for capability-claim evidence.

The implementation remains isolated from artifact models in :mod:`evidence`;
this module provides the stable Phase 1 import path.
"""

from .evidence import (
    ArtifactDigest,
    ClaimEvidence,
    EvidenceBindingError,
    verify_claim_evidence,
    verify_claim_evidence_against_artifact,
)

__all__ = [
    "ArtifactDigest",
    "ClaimEvidence",
    "EvidenceBindingError",
    "verify_claim_evidence",
    "verify_claim_evidence_against_artifact",
]
