"""Immutable selective revision helpers."""

from __future__ import annotations

from dataclasses import replace
from typing import Tuple

from .dependency_graph import InvalidationPlan
from .models import ArtifactBinding, ProductJob


def apply_invalidation(job: ProductJob, plan: InvalidationPlan) -> ProductJob:
    invalidated = tuple(
        artifact.artifact_id for artifact in job.artifacts if artifact.stage in plan.invalidated_stages
    )
    retained = tuple(
        artifact for artifact in job.artifacts if artifact.stage not in plan.invalidated_stages
    )
    return replace(
        job,
        attempt=job.attempt + 1,
        total_revision_attempts=job.total_revision_attempts + 1,
        artifacts=retained,
        invalidated_artifact_ids=tuple(sorted(set((*job.invalidated_artifact_ids, *invalidated)))),
    )


def stage_artifacts(job: ProductJob, stages: Tuple[object, ...]) -> Tuple[ArtifactBinding, ...]:
    return tuple(artifact for artifact in job.artifacts if artifact.stage in stages)
