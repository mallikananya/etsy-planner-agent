from __future__ import annotations

import dataclasses
from copy import deepcopy

import pytest

from planner_generator.release.models import ReleaseCandidate

from .helpers import release_fixture


def test_release_candidate_is_closed_immutable_and_canonically_hashed(tmp_path) -> None:
    payload, _ = release_fixture(tmp_path)
    candidate = ReleaseCandidate.from_dict(payload)
    reordered = deepcopy(payload)
    reordered["listing"]["attributes"] = {
        "orientation": "portrait",
        "occasion": "back_to_school",
    }

    assert candidate.to_dict() == payload
    assert candidate.release_sha256 == ReleaseCandidate.from_dict(reordered).release_sha256
    assert len(candidate.release_sha256) == 64
    with pytest.raises(dataclasses.FrozenInstanceError):
        candidate.release_status = "draft"  # type: ignore[misc]
    with pytest.raises(TypeError):
        candidate.listing.attributes["orientation"] = "landscape"  # type: ignore[index]


def test_release_candidate_rejects_unknown_fields_and_non_verified_status(tmp_path) -> None:
    payload, _ = release_fixture(tmp_path)
    payload["source_output_folder"] = "output/latest"
    with pytest.raises(ValueError, match="unknown fields"):
        ReleaseCandidate.from_dict(payload)

    payload, _ = release_fixture(tmp_path / "second")
    payload["release_status"] = "candidate"
    with pytest.raises(ValueError, match="verified"):
        ReleaseCandidate.from_dict(payload)


def test_release_candidate_requires_exactly_thirteen_unique_tags(tmp_path) -> None:
    payload, _ = release_fixture(tmp_path)
    payload["listing"]["tags"] = payload["listing"]["tags"][:-1]
    with pytest.raises(ValueError, match="exactly 13"):
        ReleaseCandidate.from_dict(payload)

    payload, _ = release_fixture(tmp_path / "second")
    payload["listing"]["tags"][-1] = payload["listing"]["tags"][0]
    with pytest.raises(ValueError, match="duplicate"):
        ReleaseCandidate.from_dict(payload)
