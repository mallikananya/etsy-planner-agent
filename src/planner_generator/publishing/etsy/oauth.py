"""PKCE OAuth helpers with restricted atomic credential storage."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping, Sequence
from urllib.parse import urlencode, urlparse

from planner_generator.campaign.io import atomic_write
from planner_generator.publishing.etsy.client import EtsyTransport, UrllibEtsyTransport


AUTHORIZATION_URL = "https://www.etsy.com/oauth/connect"
TOKEN_URL = "https://api.etsy.com/v3/public/oauth/token"
DEFAULT_SCOPES = ("listings_r", "listings_w", "shops_r")


@dataclass(frozen=True)
class EtsyOAuthStartResult:
    authorization_url: str
    state_path: Path
    state: Mapping[str, Any] = field(repr=False)


@dataclass(frozen=True)
class EtsyOAuthTokenResult:
    output_path: Path
    tokens: Mapping[str, Any] = field(repr=False)


def start_oauth_flow(
    api_key: str,
    redirect_uri: str,
    state_path: str | Path = ".etsy/oauth_state.json",
    scopes: Sequence[str] | None = None,
) -> EtsyOAuthStartResult:
    if not api_key:
        raise ValueError("ETSY_API_KEY is required to start OAuth.")
    _validate_redirect_uri(redirect_uri)
    selected_scopes = tuple(scopes or DEFAULT_SCOPES)
    if not selected_scopes or any(not isinstance(item, str) or not item for item in selected_scopes):
        raise ValueError("OAuth scopes must be non-empty identifiers.")
    verifier = secrets.token_urlsafe(64)[:64]
    state_value = secrets.token_urlsafe(32)[:32]
    challenge = _code_challenge(verifier)
    state = {
        "schema_version": "1.0",
        "api_key": api_key,
        "redirect_uri": redirect_uri,
        "scopes": list(selected_scopes),
        "state": state_value,
        "code_verifier": verifier,
        "code_challenge": challenge,
    }
    destination = _write_restricted_json(state_path, state)
    query = urlencode(
        {
            "response_type": "code",
            "client_id": api_key,
            "redirect_uri": redirect_uri,
            "scope": " ".join(selected_scopes),
            "state": state_value,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )
    return EtsyOAuthStartResult(
        authorization_url="{}?{}".format(AUTHORIZATION_URL, query),
        state_path=destination,
        state=MappingProxyType(state),
    )


def finish_oauth_flow(
    code: str,
    *,
    returned_state: str,
    state_path: str | Path = ".etsy/oauth_state.json",
    output_path: str | Path = ".etsy/oauth_tokens.json",
    transport: EtsyTransport | None = None,
) -> EtsyOAuthTokenResult:
    if not code:
        raise ValueError("Authorization code is required to finish OAuth.")
    state = _read_state(state_path)
    if not returned_state or not secrets.compare_digest(returned_state, str(state["state"])):
        raise ValueError("OAuth callback state does not match the stored authorization state.")
    client = transport or UrllibEtsyTransport()
    tokens = client.post_form(
        TOKEN_URL,
        {"Content-Type": "application/x-www-form-urlencoded"},
        {
            "grant_type": "authorization_code",
            "client_id": str(state["api_key"]),
            "redirect_uri": str(state["redirect_uri"]),
            "code": code,
            "code_verifier": str(state["code_verifier"]),
        },
    )
    return _store_tokens(tokens, output_path)


def refresh_oauth_token(
    api_key: str,
    refresh_token: str,
    *,
    output_path: str | Path = ".etsy/oauth_tokens.json",
    transport: EtsyTransport | None = None,
) -> EtsyOAuthTokenResult:
    if not api_key or not refresh_token:
        raise ValueError("API key and refresh token are required to refresh OAuth.")
    client = transport or UrllibEtsyTransport()
    tokens = client.post_form(
        TOKEN_URL,
        {"Content-Type": "application/x-www-form-urlencoded"},
        {
            "grant_type": "refresh_token",
            "client_id": api_key,
            "refresh_token": refresh_token,
        },
    )
    return _store_tokens(tokens, output_path)


def _read_state(path: str | Path) -> Mapping[str, Any]:
    source = Path(path)
    if source.is_symlink() or not source.is_file() or source.stat().st_size > 64 * 1024:
        raise ValueError("OAuth state path is missing, unsafe, or too large.")
    try:
        state = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("OAuth state is invalid.") from exc
    required = {"schema_version", "api_key", "redirect_uri", "scopes", "state", "code_verifier", "code_challenge"}
    if not isinstance(state, dict) or set(state) != required or state["schema_version"] != "1.0":
        raise ValueError("OAuth state contract is invalid.")
    return state


def _store_tokens(tokens: Mapping[str, Any], output_path: str | Path) -> EtsyOAuthTokenResult:
    if not isinstance(tokens, Mapping) or not tokens.get("access_token"):
        raise ValueError("OAuth token response did not contain an access token.")
    clean = dict(tokens)
    destination = _write_restricted_json(output_path, clean)
    return EtsyOAuthTokenResult(destination, MappingProxyType(clean))


def _write_restricted_json(path: str | Path, payload: Mapping[str, Any]) -> Path:
    destination = Path(path)
    if destination.exists() and destination.is_symlink():
        raise ValueError("Credential destination cannot be a symlink.")
    content = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    atomic_write(destination, content)
    os.chmod(destination, 0o600)
    return destination


def _validate_redirect_uri(value: str) -> None:
    parsed = urlparse(value)
    loopback = parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
    if parsed.scheme != "https" and not loopback:
        raise ValueError("OAuth redirect URI must use HTTPS or a loopback HTTP address.")


def _code_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
