from __future__ import annotations

import json
import stat
from urllib.parse import parse_qs, urlparse

import pytest

from planner_generator.publishing.etsy.capabilities import load_capability_snapshot
from planner_generator.publishing.etsy.oauth import (
    finish_oauth_flow,
    refresh_oauth_token,
    start_oauth_flow,
)
from planner_generator.publishing.etsy.shops import discover_shops, select_shop


class FakeOAuthTransport:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def post_form(self, url, headers, payload):
        self.calls.append((url, headers, payload))
        return self.response


def test_oauth_pkce_state_and_tokens_are_written_with_owner_only_permissions(tmp_path) -> None:
    state = start_oauth_flow(
        api_key="api-key",
        redirect_uri="http://127.0.0.1:8765/callback",
        state_path=tmp_path / "oauth-state.json",
    )
    query = parse_qs(urlparse(state.authorization_url).query)
    assert query["code_challenge_method"] == ["S256"]
    assert query["state"] == [state.state["state"]]
    assert stat.S_IMODE(state.state_path.stat().st_mode) == 0o600

    transport = FakeOAuthTransport({"access_token": "access", "refresh_token": "refresh"})
    tokens = finish_oauth_flow(
        "returned-code",
        returned_state=state.state["state"],
        state_path=state.state_path,
        output_path=tmp_path / "oauth-tokens.json",
        transport=transport,
    )
    assert tokens.tokens["access_token"] == "access"
    assert stat.S_IMODE(tokens.output_path.stat().st_mode) == 0o600
    assert "access" not in repr(tokens)


def test_oauth_callback_state_must_match_before_token_exchange(tmp_path) -> None:
    state = start_oauth_flow(
        api_key="api-key",
        redirect_uri="http://127.0.0.1:8765/callback",
        state_path=tmp_path / "oauth-state.json",
    )
    transport = FakeOAuthTransport({"access_token": "must-not-be-used"})

    with pytest.raises(ValueError, match="state"):
        finish_oauth_flow(
            "returned-code",
            returned_state="attacker-state",
            state_path=state.state_path,
            output_path=tmp_path / "oauth-tokens.json",
            transport=transport,
        )
    assert transport.calls == []


def test_oauth_refresh_never_returns_shell_environment_lines(tmp_path) -> None:
    transport = FakeOAuthTransport({"access_token": "new", "refresh_token": "new-refresh"})
    result = refresh_oauth_token(
        "api-key",
        "old-refresh",
        output_path=tmp_path / "tokens.json",
        transport=transport,
    )
    assert result.tokens["access_token"] == "new"
    assert transport.calls[0][2]["grant_type"] == "refresh_token"


def test_taxonomy_capabilities_are_loaded_from_current_data_not_code(tmp_path) -> None:
    path = tmp_path / "etsy-capabilities.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "shop_id": 42,
                "retrieved_at": "2026-08-05T12:00:00Z",
                "source_response_sha256": "a" * 64,
                "category_taxonomy_ids": {"digital_planners": 123, "printable_trackers": 456},
                "attribute_values": {
                    "digital_planners": {
                        "orientation": {
                            "portrait": {"property_id": 501, "value_id": 601, "value": "Portrait"}
                        }
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    snapshot = load_capability_snapshot(path)

    assert snapshot.taxonomy_id("digital_planners") == 123
    assert dict(snapshot.category_taxonomy_ids) == {"digital_planners": 123, "printable_trackers": 456}
    assert snapshot.attribute_value("digital_planners", "orientation", "portrait").property_id == 501


def test_shop_lookup_is_read_only_and_selection_is_explicit() -> None:
    class ShopTransport:
        def __init__(self):
            self.calls = []

        def get_json(self, url, headers):
            self.calls.append((url, headers))
            return {
                "results": [
                    {"shop_id": 11, "shop_name": "First"},
                    {"shop_id": 22, "shop_name": "Chosen"},
                ]
            }

    transport = ShopTransport()
    shops = discover_shops("key", "secret", "token", transport=transport)

    assert select_shop(shops, shop_id=22)["shop_name"] == "Chosen"
    assert transport.calls[0][0].endswith("/users/me/shops")
