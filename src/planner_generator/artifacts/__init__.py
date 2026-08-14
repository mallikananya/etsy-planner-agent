"""Deterministic artifact coordinates, records, hashing, and atomic storage.

Use :class:`ProductRunPaths` to derive every Phase 1 path. Write rendered files
with :class:`ArtifactStore`, build records from their exact bytes, and call
``publish_manifest`` last; publication revalidates all files before an atomic
replace of ``manifests/artifact-manifest.json``.
"""

from planner_generator.artifacts.hashing import (
    canonical_json,
    canonical_json_bytes,
    canonical_sha256,
    sha256_bytes,
    sha256_file,
)
from planner_generator.artifacts.models import (
    CURRENT_MANIFEST_SCHEMA_VERSION,
    ArtifactManifest,
    ArtifactProvenance,
    AssetRecord,
)
from planner_generator.artifacts.paths import ProductRunPaths
from planner_generator.artifacts.store import ArtifactStore

__all__ = [
    "CURRENT_MANIFEST_SCHEMA_VERSION",
    "ArtifactManifest",
    "ArtifactProvenance",
    "ArtifactStore",
    "AssetRecord",
    "ProductRunPaths",
    "canonical_json",
    "canonical_json_bytes",
    "canonical_sha256",
    "sha256_bytes",
    "sha256_file",
]
