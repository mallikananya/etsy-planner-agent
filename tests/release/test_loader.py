from __future__ import annotations

import json

from planner_generator.release.loader import load_release_candidate, write_release_candidate

from .helpers import release_fixture


def test_release_loader_round_trips_only_the_explicit_manifest(tmp_path) -> None:
    payload, _ = release_fixture(tmp_path / "artifacts")
    source = tmp_path / "release.json"
    source.write_text(json.dumps(payload), encoding="utf-8")

    candidate = load_release_candidate(source)
    output = write_release_candidate(candidate, tmp_path / "copied-release.json")

    assert json.loads(output.read_text(encoding="utf-8")) == payload
    assert candidate.release_sha256 == load_release_candidate(output).release_sha256
