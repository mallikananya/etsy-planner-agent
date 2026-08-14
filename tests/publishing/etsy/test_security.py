from __future__ import annotations

from planner_generator.publishing.etsy.operations import redact_sensitive


def test_secret_redaction_is_recursive_and_does_not_mutate_the_input() -> None:
    payload = {
        "access_token": "oauth-token-value",
        "api_key": "api-key-value",
        "authorization": "Bearer oauth-token-value",
        "error": "request failed: Bearer oauth-token-value",
        "nested": [{"refresh_token": "refresh-token-value", "safe": "listing-1001"}],
    }

    redacted = redact_sensitive(payload, secret_values=("oauth-token-value", "api-key-value", "refresh-token-value"))

    rendered = repr(redacted)
    assert "oauth-token-value" not in rendered
    assert "api-key-value" not in rendered
    assert "refresh-token-value" not in rendered
    assert redacted["access_token"] == "[REDACTED]"
    assert redacted["nested"][0]["safe"] == "listing-1001"
    assert payload["access_token"] == "oauth-token-value"
