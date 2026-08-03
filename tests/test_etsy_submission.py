from pathlib import Path

import pytest

from planner_generator.exports.bundle_exporter import LegacyGenerationDisabledError
from planner_generator.etsy_integration.api import EtsyDraftApiClient
from planner_generator.etsy_integration.config import EtsyApiConfig
from planner_generator.etsy_integration.submission import submit_etsy_draft


class FakeTransport:
    def __init__(self):
        self.calls = []
        self.multipart_calls = []

    def get_json(self, url, headers):
        raise AssertionError("Submission should not use shop lookup GET requests.")

    def post_json(self, url, headers, payload):
        self.calls.append({"url": url, "headers": headers, "payload": payload})
        return {"listing_id": 123456789, "state": "draft"}

    def post_form(self, url, headers, payload):
        raise AssertionError("Submission should not use OAuth form posts.")

    def post_multipart(self, url, headers, fields, files):
        self.multipart_calls.append({"url": url, "headers": headers, "fields": fields, "files": files})
        if url.endswith("/images"):
            return {"listing_image_id": len(self.multipart_calls)}
        return {"listing_file_id": len(self.multipart_calls)}


def test_etsy_config_validates_missing_live_fields():
    config = EtsyApiConfig(api_key="", access_token="", shop_id="", taxonomy_id="", price="", quantity=0)

    with pytest.raises(ValueError, match="Missing Etsy API configuration"):
        config.validate_for_live_submission()


@pytest.mark.parametrize("mode", ["dry-run", "live"])
def test_submit_etsy_draft_is_blocked_before_reading_writing_or_network(tmp_path: Path, mode: str) -> None:
    transport = FakeTransport()
    client = EtsyDraftApiClient(config=_valid_config(), transport=transport)

    with pytest.raises(LegacyGenerationDisabledError, match="disabled in Phase 1"):
        submit_etsy_draft(
            tmp_path / "missing-payload.json",
            tmp_path / "submission",
            mode=mode,
            config=_valid_config(),
            api_client=client,
        )

    assert transport.calls == []
    assert transport.multipart_calls == []
    assert list(tmp_path.iterdir()) == []


def test_etsy_api_write_methods_are_blocked_before_transport_or_file_access(tmp_path: Path) -> None:
    transport = FakeTransport()
    client = EtsyDraftApiClient(config=_valid_config(), transport=transport)

    with pytest.raises(LegacyGenerationDisabledError, match="disabled in Phase 1"):
        client.create_draft_listing({"title": "Fixture"})
    with pytest.raises(LegacyGenerationDisabledError, match="disabled in Phase 1"):
        client.upload_listing_image(42, tmp_path / "missing.png")
    with pytest.raises(LegacyGenerationDisabledError, match="disabled in Phase 1"):
        client.upload_listing_file(42, tmp_path / "missing.pdf")

    assert transport.calls == []
    assert transport.multipart_calls == []


def _valid_config() -> EtsyApiConfig:
    return EtsyApiConfig(
        api_key="api-key",
        access_token="access-token",
        shop_id="42",
        taxonomy_id="1234",
        price="9.99",
        quantity=999,
        api_secret="api-secret",
    )
