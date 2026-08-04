from pathlib import Path

import pytest

from planner_generator.exports.bundle_exporter import LegacyGenerationDisabledError
from planner_generator.etsy_integration.client import EtsyDraftClient


def test_draft_client_is_blocked_before_reading_or_writing(tmp_path: Path) -> None:
    with pytest.raises(LegacyGenerationDisabledError, match="disabled in Phase 1"):
        EtsyDraftClient().create_draft_plan(tmp_path / "missing-manifest.json", tmp_path / "listing")

    assert list(tmp_path.iterdir()) == []
