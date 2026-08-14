from __future__ import annotations

import hashlib
import io
from pathlib import Path
import urllib.error

import pytest

from planner_generator.publishing.etsy.client import (
    EtsyApiClient,
    EtsyApiConfig,
    EtsyHttpError,
    UploadFile,
    UrllibEtsyTransport,
)
from planner_generator.publishing.etsy.operations import RetryableEtsyError
from planner_generator.publishing.etsy.operations import UncertainEtsyWriteError


class RecordingTransport:
    def __init__(self) -> None:
        self.calls = []

    def get_json(self, url, headers):
        self.calls.append(("GET", url, headers, None))
        if url.endswith("/images"):
            return {"results": [{"listing_image_id": 3, "rank": 1}]}
        if url.endswith("/files"):
            return {"results": [{"listing_file_id": 4, "name": "Planner.zip", "rank": 1}]}
        if url.endswith("/properties"):
            return {"results": [{"property_id": 501, "value_ids": [601], "values": ["Portrait"]}]}
        return {
            "listing_id": 9,
            "state": "draft",
            "title": "Title",
            "description": "Description",
            "tags": ["one"],
            "taxonomy_id": 123,
            "attributes": {"orientation": "portrait"},
            "price": {"amount": 1200, "divisor": 100},
            "quantity": 999,
            "type": "download",
        }

    def post_form(self, url, headers, payload):
        self.calls.append(("POST_FORM", url, headers, payload))
        return {"listing_id": 9, "state": "draft"}

    def patch_form(self, url, headers, payload):
        self.calls.append(("PATCH_FORM", url, headers, payload))
        return {"listing_id": 9, "state": "active", "url": "https://www.etsy.com/listing/9"}

    def put_form(self, url, headers, payload):
        self.calls.append(("PUT_FORM", url, headers, payload))
        return {"property_id": 501, "value_ids": [601], "values": ["Portrait"]}

    def post_multipart(self, url, headers, fields, files):
        self.calls.append(("POST_MULTIPART", url, headers, (fields, files)))
        return {"listing_image_id": 3} if url.endswith("/images") else {"listing_file_id": 4}


def test_api_client_keeps_credentials_out_of_product_payload_and_maps_live_taxonomy(tmp_path: Path) -> None:
    transport = RecordingTransport()
    client = EtsyApiClient(
        EtsyApiConfig(api_key="key", api_secret="secret", access_token="token", shop_id=42),
        transport=transport,
        taxonomy_by_category={"digital_planners": 123},
    )
    response = client.create_draft(
        {
            "title": "Title",
            "description": "Description",
            "tags": ["one"],
            "category": "digital_planners",
            "attributes": {"orientation": "portrait"},
            "price": "12.00",
            "quantity": 999,
            "digital_product": True,
            "type": "download",
            "who_made": "i_did",
            "when_made": "made_to_order",
            "state": "draft",
        },
        idempotency_key="release-key",
    )

    assert response["listing_id"] == 9
    _, _, headers, form = transport.calls[0]
    assert form["taxonomy_id"] == "123"
    assert form["type"] == "download"
    assert "category" not in form and "attributes" not in form and "access_token" not in form
    assert headers["Authorization"] == "Bearer token"
    assert headers["X-Idempotency-Key"] == "release-key"
    assert "token" not in repr(client)


def test_client_uploads_exact_paths_and_fetches_normalized_remote_state(tmp_path: Path) -> None:
    image = tmp_path / "hero.png"
    image.write_bytes(b"image")
    customer = tmp_path / "Planner.zip"
    customer.write_bytes(b"zip")
    transport = RecordingTransport()
    client = EtsyApiClient(
        EtsyApiConfig(api_key="key", api_secret="secret", access_token="token", shop_id=42),
        transport=transport,
        taxonomy_by_category={"digital_planners": 123},
    )

    client.upload_listing_image(
        9,
        image,
        upload_order=1,
        artifact_hash=hashlib.sha256(image.read_bytes()).hexdigest(),
    )
    client.upload_listing_file(
        9,
        customer,
        upload_name="Planner.zip",
        upload_order=1,
        artifact_hash=hashlib.sha256(customer.read_bytes()).hexdigest(),
    )
    snapshot = client.fetch_draft(9)
    published = client.publish_listing(9)

    assert snapshot["category"] == "digital_planners"
    assert snapshot["price"] == "12.00"
    assert snapshot["images"][0]["rank"] == 1
    assert snapshot["files"][0]["name"] == "Planner.zip"
    assert published["state"] == "active"


def test_client_applies_only_attribute_values_from_the_live_capability_snapshot() -> None:
    transport = RecordingTransport()
    client = EtsyApiClient(
        EtsyApiConfig(api_key="key", api_secret="secret", access_token="token", shop_id=42),
        transport=transport,
        taxonomy_by_category={"digital_planners": 123},
        attribute_values={
            "digital_planners": {
                "orientation": {
                    "portrait": {
                        "property_id": 501,
                        "value_id": 601,
                        "value": "Portrait",
                    }
                }
            }
        },
    )

    client.apply_listing_attribute(9, "digital_planners", "orientation", "portrait")
    snapshot = client.fetch_draft(9)

    method, url, _, payload = transport.calls[0]
    assert method == "PUT_FORM"
    assert url.endswith("/listings/9/properties/501")
    assert payload == {"value_ids": [601], "values": ["Portrait"]}
    assert snapshot["attributes"] == {"orientation": "portrait"}
    assert any(call[1].endswith("/properties") for call in transport.calls)


@pytest.mark.parametrize("status", [429, 500, 503])
def test_transport_classifies_rate_limit_and_server_failures_as_retryable(status: int) -> None:
    with pytest.raises(RetryableEtsyError):
        UrllibEtsyTransport.classify_error(EtsyHttpError(status, "temporary", {}))


def test_transport_does_not_retry_authentication_or_invalid_payloads() -> None:
    with pytest.raises(EtsyHttpError):
        UrllibEtsyTransport.classify_error(EtsyHttpError(401, "Bearer private-token", {}))


def test_runtime_config_validates_environment_and_keeps_secrets_out_of_repr(monkeypatch) -> None:
    monkeypatch.setenv("ETSY_API_KEY", "key")
    monkeypatch.setenv("ETSY_API_SECRET", "secret")
    monkeypatch.setenv("ETSY_ACCESS_TOKEN", "token")
    monkeypatch.setenv("ETSY_SHOP_ID", "42")
    config = EtsyApiConfig.from_env()

    assert config.shop_id == 42
    assert "secret" not in repr(config)
    with pytest.raises(ValueError, match="shop_id"):
        EtsyApiConfig(api_key="key", api_secret="secret", access_token="token", shop_id=0)
    with pytest.raises(ValueError, match="HTTPS"):
        EtsyApiConfig(
            api_key="key",
            api_secret="secret",
            access_token="token",
            shop_id=42,
            api_base_url="http://api.example.test",
        )
    monkeypatch.setenv("ETSY_SHOP_ID", "not-a-number")
    with pytest.raises(ValueError, match="ETSY_SHOP_ID"):
        EtsyApiConfig.from_env()


def test_transport_encodes_forms_and_multipart_without_network(tmp_path, monkeypatch) -> None:
    transport = UrllibEtsyTransport()
    calls = []

    def record(method, url, headers, body=None, *, timeout=30):
        calls.append((method, url, headers, body, timeout))
        return {"ok": True}

    monkeypatch.setattr(transport, "_request", record)
    upload = tmp_path / "source.bin"
    upload.write_bytes(b"exact-bytes")

    transport.get_json("https://api.example.test/read", {"A": "B"})
    transport.post_form("https://api.example.test/post", {}, {"tags": ["one", "two"]})
    transport.patch_form("https://api.example.test/patch", {}, {"state": "active"})
    transport.put_form("https://api.example.test/put", {}, {"value_ids": [3]})
    transport.post_multipart(
        "https://api.example.test/upload",
        {},
        {"rank": "1"},
        {
            "file": UploadFile(
                filename="Customer Name.zip",
                content=upload.read_bytes(),
                content_type="application/octet-stream",
            )
        },
    )

    assert [call[0] for call in calls] == ["GET", "POST", "PATCH", "PUT", "POST"]
    assert b"tags=one&tags=two" in calls[1][3]
    assert b'filename="Customer Name.zip"' in calls[4][3]
    assert calls[4][4] == 60


class _UrlResponse:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self) -> bytes:
        return self.payload


@pytest.mark.parametrize(
    ("payload", "expected"),
    [(b"", {}), (b'{"ok": true}', {"ok": True})],
)
def test_transport_decodes_successful_object_responses(monkeypatch, payload, expected) -> None:
    monkeypatch.setattr("urllib.request.urlopen", lambda request, timeout: _UrlResponse(payload))
    assert UrllibEtsyTransport().get_json("https://api.example.test/read", {}) == expected


@pytest.mark.parametrize("payload", [b"not-json", b"[]"])
def test_transport_rejects_invalid_response_shapes(monkeypatch, payload) -> None:
    monkeypatch.setattr("urllib.request.urlopen", lambda request, timeout: _UrlResponse(payload))
    with pytest.raises(EtsyHttpError, match="status 502"):
        UrllibEtsyTransport().get_json("https://api.example.test/read", {})


def test_transport_distinguishes_retryable_reads_from_uncertain_writes(monkeypatch) -> None:
    def unavailable(request, timeout):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr("urllib.request.urlopen", unavailable)
    transport = UrllibEtsyTransport()
    with pytest.raises(RetryableEtsyError, match="Temporary"):
        transport.get_json("https://api.example.test/read", {})
    with pytest.raises(UncertainEtsyWriteError, match="uncertain"):
        transport.post_form("https://api.example.test/write", {}, {"state": "draft"})


def test_transport_redacts_http_error_body_and_headers(monkeypatch) -> None:
    def forbidden(request, timeout):
        raise urllib.error.HTTPError(
            request.full_url,
            401,
            "unauthorized",
            {"Authorization": "Bearer private", "X-Request-Id": "safe-id"},
            io.BytesIO(b"Bearer private-token"),
        )

    monkeypatch.setattr("urllib.request.urlopen", forbidden)
    with pytest.raises(EtsyHttpError) as raised:
        UrllibEtsyTransport().get_json("https://api.example.test/read", {})
    assert "private-token" not in str(raised.value)
    assert raised.value.response_headers == {"X-Request-Id": "safe-id"}


def test_write_side_server_error_is_uncertain_and_never_blindly_retried(monkeypatch) -> None:
    def failed_after_write(request, timeout):
        raise urllib.error.HTTPError(
            request.full_url,
            503,
            "upstream unavailable",
            {},
            io.BytesIO(b"temporary"),
        )

    monkeypatch.setattr("urllib.request.urlopen", failed_after_write)
    with pytest.raises(UncertainEtsyWriteError, match="reconcile"):
        UrllibEtsyTransport().post_form(
            "https://api.example.test/write",
            {},
            {"state": "draft"},
        )


def test_api_client_rejects_stale_taxonomy_attributes_and_changed_uploads(tmp_path) -> None:
    config = EtsyApiConfig(api_key="key", api_secret="secret", access_token="token", shop_id=42)
    with pytest.raises(ValueError, match="taxonomy"):
        EtsyApiClient(config, RecordingTransport(), taxonomy_by_category={})
    client = EtsyApiClient(config, RecordingTransport(), taxonomy_by_category={"digital_planners": 123})
    with pytest.raises(ValueError, match="idempotency"):
        client.create_draft({}, idempotency_key="")
    with pytest.raises(ValueError, match="taxonomy snapshot"):
        client.create_draft({"category": "missing"}, idempotency_key="release-key")
    with pytest.raises(ValueError, match="capability snapshot"):
        client.apply_listing_attribute(9, "digital_planners", "orientation", "portrait")

    upload = tmp_path / "upload.png"
    upload.write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        client.upload_listing_image(9, upload, upload_order=1, artifact_hash="0" * 64)
    with pytest.raises(ValueError, match="existing"):
        client.upload_listing_file(
            9,
            tmp_path / "missing.zip",
            upload_name="Missing.zip",
            upload_order=1,
            artifact_hash="0" * 64,
        )


def test_upload_uses_the_same_hash_verified_bytes_even_if_source_changes(tmp_path) -> None:
    source = tmp_path / "hero.png"
    source.write_bytes(b"reviewed-bytes")

    class SwapAttemptTransport(RecordingTransport):
        def post_multipart(self, url, headers, fields, files):
            source.write_bytes(b"unreviewed-replacement")
            self.uploaded_content = files["image"].content
            return {"listing_image_id": 3}

    transport = SwapAttemptTransport()
    client = EtsyApiClient(
        EtsyApiConfig(api_key="key", api_secret="secret", access_token="token", shop_id=42),
        transport=transport,
        taxonomy_by_category={"digital_planners": 123},
    )
    client.upload_listing_image(
        9,
        source,
        upload_order=1,
        artifact_hash=hashlib.sha256(b"reviewed-bytes").hexdigest(),
    )

    assert transport.uploaded_content == b"reviewed-bytes"
