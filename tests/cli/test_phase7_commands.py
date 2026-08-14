from __future__ import annotations

import json

import pytest

from planner_generator.cli.main import main

from tests.release.helpers import release_fixture


def _release_manifest(tmp_path):
    artifact_root = tmp_path / "artifacts"
    payload, _ = release_fixture(artifact_root)
    manifest = tmp_path / "release-candidate.json"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    return manifest, artifact_root


def test_phase7_validate_and_simulate_commands_are_local_and_draft_only(tmp_path, capsys) -> None:
    manifest, artifact_root = _release_manifest(tmp_path)
    output = tmp_path / "phase7-output"

    main(
        [
            "validate-release-candidate",
            "--release",
            str(manifest),
            "--artifact-root",
            str(artifact_root),
            "--output",
            str(output / "preflight.json"),
        ]
    )
    assert "Release candidate valid" in capsys.readouterr().out

    main(
        [
            "simulate-etsy-release",
            "--release",
            str(manifest),
            "--artifact-root",
            str(artifact_root),
            "--output",
            str(output / "simulation"),
        ]
    )
    rendered = capsys.readouterr().out
    receipt = json.loads((output / "simulation" / "etsy-draft-receipt.json").read_text(encoding="utf-8"))
    preflight = json.loads(
        (output / "simulation" / "etsy-preflight-report.json").read_text(encoding="utf-8")
    )
    verification = json.loads(
        (output / "simulation" / "etsy-remote-verification.json").read_text(encoding="utf-8")
    )
    assert "mock Etsy draft verified" in rendered
    assert receipt["verification_status"] == "MATCH"
    assert receipt["publication_performed"] is False
    assert preflight["decision"] == "PASS"
    assert verification["status"] == "MATCH"
    assert (output / "simulation" / "etsy-draft-payload.json").is_file()


def test_remote_draft_command_requires_explicit_confirmation_before_credentials(tmp_path, monkeypatch) -> None:
    manifest, artifact_root = _release_manifest(tmp_path)
    for key in ("ETSY_API_KEY", "ETSY_API_SECRET", "ETSY_ACCESS_TOKEN", "ETSY_SHOP_ID"):
        monkeypatch.delenv(key, raising=False)

    with pytest.raises(PermissionError, match="confirm-create-draft"):
        main(
            [
                "etsy",
                "create-draft",
                "--release",
                str(manifest),
                "--artifact-root",
                str(artifact_root),
                "--capabilities",
                str(tmp_path / "missing-capabilities.json"),
                "--output",
                str(tmp_path / "remote"),
            ]
        )
