from __future__ import annotations

import hashlib

import pytest

from planner_generator.release.models import ReleaseCandidate
from planner_generator.release.validation import ReleaseValidationError, validate_release_candidate

from .helpers import release_fixture


def test_preflight_verifies_every_exact_artifact_and_archive(tmp_path) -> None:
    payload, _ = release_fixture(tmp_path)
    candidate = ReleaseCandidate.from_dict(payload)

    report = validate_release_candidate(candidate, tmp_path)

    assert report.decision == "PASS"
    assert report.release_sha256 == candidate.release_sha256
    assert report.verified_artifact_ids == (
        "customer-zip",
        "hero-image",
        "overview-image",
        "download-instructions",
    )
    assert report.failures == ()


def test_preflight_rejects_an_artifact_modified_after_release_creation(tmp_path) -> None:
    payload, paths = release_fixture(tmp_path)
    candidate = ReleaseCandidate.from_dict(payload)
    paths["hero"].write_bytes(paths["hero"].read_bytes() + b"tampered")

    with pytest.raises(ReleaseValidationError, match="hero-image.*hash"):
        validate_release_candidate(candidate, tmp_path)


@pytest.mark.parametrize("member", ["../escape.txt", "/absolute.txt", "nested/../../escape.txt"])
def test_preflight_rejects_unsafe_zip_members(tmp_path, member: str) -> None:
    payload, _ = release_fixture(tmp_path, unsafe_zip_member=member)
    candidate = ReleaseCandidate.from_dict(payload)

    with pytest.raises(ReleaseValidationError, match="unsafe ZIP member"):
        validate_release_candidate(candidate, tmp_path)


@pytest.mark.parametrize("member", [".env", "__MACOSX/._private", "cache/.DS_Store", "oauth_tokens.json"])
def test_preflight_rejects_private_hidden_or_cache_files_inside_customer_zip(tmp_path, member: str) -> None:
    payload, _ = release_fixture(tmp_path, unsafe_zip_member=member)
    candidate = ReleaseCandidate.from_dict(payload)

    with pytest.raises(ReleaseValidationError, match="forbidden ZIP member"):
        validate_release_candidate(candidate, tmp_path)


def test_preflight_rejects_paths_outside_the_explicit_artifact_root(tmp_path) -> None:
    payload, _ = release_fixture(tmp_path)
    payload["instructions"]["path"] = "../outside.pdf"
    payload["instructions"]["content_hash"] = hashlib.sha256(b"outside").hexdigest()

    with pytest.raises(ValueError, match="artifact root"):
        ReleaseCandidate.from_dict(payload)
