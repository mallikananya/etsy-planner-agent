"""Deterministic local idempotency coordinates for Etsy operations."""

from __future__ import annotations

import hashlib

from planner_generator.release.models import ReleaseCandidate


def release_idempotency_key(candidate: ReleaseCandidate) -> str:
    if not isinstance(candidate, ReleaseCandidate):
        raise TypeError("candidate must be a ReleaseCandidate.")
    digest = hashlib.sha256(
        "etsy-draft:v1:{}:{}".format(candidate.release_id, candidate.release_sha256).encode("utf-8")
    ).hexdigest()
    return "etsy-release-{}".format(digest)


def operation_id(candidate: ReleaseCandidate, operation_type: str, coordinate: str) -> str:
    digest = hashlib.sha256(
        "{}:{}:{}:{}".format(
            candidate.release_id,
            candidate.release_sha256,
            operation_type,
            coordinate,
        ).encode("utf-8")
    ).hexdigest()
    return "etsy-{}-{}".format(operation_type.replace("_", "-"), digest[:24])
