"""Low-level Etsy Open API v3 adapter with typed, redacted failures."""

from __future__ import annotations

import json
import hashlib
import mimetypes
import os
import secrets
import stat
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Mapping, Protocol

from planner_generator.publishing.etsy.operations import (
    RetryableEtsyError,
    UncertainEtsyWriteError,
    redact_sensitive,
)


DEFAULT_API_BASE_URL = "https://api.etsy.com/v3/application"
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


@dataclass(frozen=True)
class UploadFile:
    """One hash-verified immutable multipart payload."""

    filename: str
    content: bytes = field(repr=False)
    content_type: str


class EtsyHttpError(RuntimeError):
    def __init__(self, status: int, message: str, headers: Mapping[str, Any]) -> None:
        self.status = int(status)
        self.response_body_sha256 = hashlib.sha256(message.encode("utf-8", errors="replace")).hexdigest()
        self.response_headers = {
            str(key): str(value)
            for key, value in redact_sensitive(dict(headers)).items()
            if str(key).lower() not in {"authorization", "set-cookie"}
        }
        super().__init__(
            "Etsy API request failed with status {}; response body SHA-256 {}.".format(
                self.status, self.response_body_sha256
            )
        )


class EtsyTransport(Protocol):
    def get_json(self, url: str, headers: Mapping[str, str]) -> Mapping[str, Any]: ...

    def post_form(
        self, url: str, headers: Mapping[str, str], payload: Mapping[str, Any]
    ) -> Mapping[str, Any]: ...

    def patch_form(
        self, url: str, headers: Mapping[str, str], payload: Mapping[str, Any]
    ) -> Mapping[str, Any]: ...

    def put_form(
        self, url: str, headers: Mapping[str, str], payload: Mapping[str, Any]
    ) -> Mapping[str, Any]: ...

    def post_multipart(
        self,
        url: str,
        headers: Mapping[str, str],
        fields: Mapping[str, str],
        files: Mapping[str, UploadFile],
    ) -> Mapping[str, Any]: ...


@dataclass(frozen=True)
class EtsyApiConfig:
    api_key: str = field(repr=False)
    api_secret: str = field(repr=False)
    access_token: str = field(repr=False)
    shop_id: int
    api_base_url: str = DEFAULT_API_BASE_URL

    def __post_init__(self) -> None:
        for name in ("api_key", "api_secret", "access_token"):
            if not isinstance(getattr(self, name), str) or not getattr(self, name):
                raise ValueError("{} is required for an Etsy operational run.".format(name))
        if isinstance(self.shop_id, bool) or not isinstance(self.shop_id, int) or self.shop_id < 1:
            raise ValueError("shop_id must be a positive integer.")
        if not self.api_base_url.startswith("https://"):
            raise ValueError("Etsy api_base_url must use HTTPS.")

    @classmethod
    def from_env(cls) -> "EtsyApiConfig":
        raw_shop = os.environ.get("ETSY_SHOP_ID", "")
        try:
            shop_id = int(raw_shop)
        except ValueError as exc:
            raise ValueError("ETSY_SHOP_ID must be a positive integer.") from exc
        return cls(
            api_key=os.environ.get("ETSY_API_KEY", ""),
            api_secret=os.environ.get("ETSY_API_SECRET", ""),
            access_token=os.environ.get("ETSY_ACCESS_TOKEN", ""),
            shop_id=shop_id,
            api_base_url=os.environ.get("ETSY_API_BASE_URL", DEFAULT_API_BASE_URL),
        )

    def headers(self) -> Dict[str, str]:
        return {
            "Accept": "application/json",
            "Authorization": "Bearer {}".format(self.access_token),
            "x-api-key": "{}:{}".format(self.api_key, self.api_secret),
        }


class UrllibEtsyTransport:
    @staticmethod
    def classify_error(error: EtsyHttpError) -> None:
        if error.status == 429 or 500 <= error.status <= 599:
            raise RetryableEtsyError(str(error)) from error
        raise error

    def get_json(self, url: str, headers: Mapping[str, str]) -> Mapping[str, Any]:
        return self._request("GET", url, headers)

    def post_form(
        self, url: str, headers: Mapping[str, str], payload: Mapping[str, Any]
    ) -> Mapping[str, Any]:
        body = urllib.parse.urlencode(payload, doseq=True).encode("utf-8")
        request_headers = {**headers, "Content-Type": "application/x-www-form-urlencoded"}
        return self._request("POST", url, request_headers, body)

    def patch_form(
        self, url: str, headers: Mapping[str, str], payload: Mapping[str, Any]
    ) -> Mapping[str, Any]:
        body = urllib.parse.urlencode(payload, doseq=True).encode("utf-8")
        request_headers = {**headers, "Content-Type": "application/x-www-form-urlencoded"}
        return self._request("PATCH", url, request_headers, body)

    def put_form(
        self, url: str, headers: Mapping[str, str], payload: Mapping[str, Any]
    ) -> Mapping[str, Any]:
        body = urllib.parse.urlencode(payload, doseq=True).encode("utf-8")
        request_headers = {**headers, "Content-Type": "application/x-www-form-urlencoded"}
        return self._request("PUT", url, request_headers, body)

    def post_multipart(
        self,
        url: str,
        headers: Mapping[str, str],
        fields: Mapping[str, str],
        files: Mapping[str, UploadFile],
    ) -> Mapping[str, Any]:
        boundary = "----atelier-aurelia-{}".format(secrets.token_hex(12))
        body = _multipart_body(boundary, fields, files)
        request_headers = {**headers, "Content-Type": "multipart/form-data; boundary={}".format(boundary)}
        return self._request("POST", url, request_headers, body, timeout=60)

    def _request(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes | None = None,
        *,
        timeout: int = 30,
    ) -> Mapping[str, Any]:
        request = urllib.request.Request(url=url, data=body, headers=dict(headers), method=method)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = response.read()
        except urllib.error.HTTPError as error:
            response_body = error.read().decode("utf-8", errors="replace")
            response_headers = dict(error.headers.items()) if error.headers is not None else {}
            api_error = EtsyHttpError(error.code, response_body, response_headers)
            if method in {"POST", "PATCH", "PUT", "DELETE"} and 500 <= api_error.status <= 599:
                raise UncertainEtsyWriteError(
                    "Etsy write outcome is uncertain; reconcile remote state before retrying."
                ) from api_error
            self.classify_error(api_error)
            raise AssertionError("classify_error must raise")
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            if method in {"POST", "PATCH", "PUT", "DELETE"}:
                raise UncertainEtsyWriteError(
                    "Etsy write outcome is uncertain; reconcile remote state before retrying."
                ) from error
            raise RetryableEtsyError("Temporary Etsy transport failure.") from error
        if not payload:
            return {}
        try:
            parsed = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise EtsyHttpError(502, "Etsy returned an invalid JSON response.", {}) from exc
        if not isinstance(parsed, dict):
            raise EtsyHttpError(502, "Etsy returned a non-object JSON response.", {})
        return parsed


@dataclass(frozen=True)
class EtsyApiClient:
    config: EtsyApiConfig
    transport: EtsyTransport
    taxonomy_by_category: Mapping[str, int]
    attribute_values: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        mapping = dict(self.taxonomy_by_category)
        if not mapping or any(not isinstance(value, int) or value < 1 for value in mapping.values()):
            raise ValueError("taxonomy_by_category must contain current positive Etsy taxonomy IDs.")
        object.__setattr__(self, "taxonomy_by_category", mapping)
        object.__setattr__(self, "attribute_values", dict(self.attribute_values))

    def create_draft(self, payload: Mapping[str, Any], *, idempotency_key: str) -> Mapping[str, Any]:
        if not idempotency_key:
            raise ValueError("A local release idempotency key is required.")
        category = str(payload.get("category", ""))
        taxonomy_id = self.taxonomy_by_category.get(category)
        if taxonomy_id is None:
            raise ValueError("Release category is absent from the current Etsy taxonomy snapshot.")
        form = {
            "quantity": str(payload["quantity"]),
            "title": str(payload["title"]),
            "description": str(payload["description"]),
            "price": str(payload["price"]),
            "who_made": str(payload["who_made"]),
            "when_made": str(payload["when_made"]),
            "taxonomy_id": str(taxonomy_id),
            "type": "download",
            "tags": list(payload["tags"]),
        }
        return self.transport.post_form(
            "{}/shops/{}/listings".format(self.config.api_base_url, self.config.shop_id),
            {**self.config.headers(), "X-Idempotency-Key": idempotency_key},
            form,
        )

    def upload_listing_image(
        self,
        listing_id: int,
        path: Path,
        *,
        upload_order: int,
        artifact_hash: str,
    ) -> Mapping[str, Any]:
        upload = _verified_upload_file(path, artifact_hash, path.name)
        return self.transport.post_multipart(
            "{}/shops/{}/listings/{}/images".format(self.config.api_base_url, self.config.shop_id, listing_id),
            self.config.headers(),
            {"rank": str(upload_order)},
            {"image": upload},
        )

    def apply_listing_attribute(
        self,
        listing_id: int,
        category: str,
        attribute_name: str,
        attribute_value: str,
    ) -> Mapping[str, Any]:
        try:
            specification = self.attribute_values[category][attribute_name][attribute_value]
        except (KeyError, TypeError) as exc:
            raise ValueError("Listing attribute is absent from the current Etsy capability snapshot.") from exc
        if hasattr(specification, "to_dict"):
            specification = specification.to_dict()
        details = dict(specification)
        payload: Dict[str, Any] = {
            "value_ids": [int(details["value_id"])],
            "values": [str(details["value"])],
        }
        if details.get("scale_id") is not None:
            payload["scale_id"] = int(details["scale_id"])
        return self.transport.put_form(
            "{}/shops/{}/listings/{}/properties/{}".format(
                self.config.api_base_url,
                self.config.shop_id,
                listing_id,
                int(details["property_id"]),
            ),
            self.config.headers(),
            payload,
        )

    def upload_listing_file(
        self,
        listing_id: int,
        path: Path,
        *,
        upload_name: str,
        upload_order: int,
        artifact_hash: str,
    ) -> Mapping[str, Any]:
        upload = _verified_upload_file(path, artifact_hash, upload_name)
        return self.transport.post_multipart(
            "{}/shops/{}/listings/{}/files".format(self.config.api_base_url, self.config.shop_id, listing_id),
            self.config.headers(),
            {},
            {"file": upload},
        )

    def fetch_draft(self, listing_id: int) -> Mapping[str, Any]:
        headers = self.config.headers()
        listing = self.transport.get_json(
            "{}/listings/{}".format(self.config.api_base_url, listing_id), headers
        )
        images = self.transport.get_json(
            "{}/listings/{}/images".format(self.config.api_base_url, listing_id), headers
        )
        files = self.transport.get_json(
            "{}/shops/{}/listings/{}/files".format(self.config.api_base_url, self.config.shop_id, listing_id), headers
        )
        taxonomy_id = int(listing.get("taxonomy_id", 0))
        category = next(
            (name for name, value in self.taxonomy_by_category.items() if value == taxonomy_id),
            "",
        )
        if self.attribute_values:
            properties = self.transport.get_json(
                "{}/shops/{}/listings/{}/properties".format(
                    self.config.api_base_url, self.config.shop_id, listing_id
                ),
                headers,
            )
            attributes = _decode_attributes(
                self.attribute_values.get(category, {}),
                properties.get("results", []),
            )
        else:
            attributes = dict(listing.get("attributes", {}))
        return {
            "listing_id": int(listing.get("listing_id", 0)),
            "state": str(listing.get("state", "")),
            "title": str(listing.get("title", "")),
            "description": str(listing.get("description", "")),
            "tags": list(listing.get("tags", [])),
            "category": category,
            "attributes": attributes,
            "price": _money_string(listing.get("price")),
            "quantity": int(listing.get("quantity", 0)),
            "digital_product": str(listing.get("type", "")) == "download",
            "images": list(images.get("results", [])),
            "files": [
                {
                    **dict(item),
                    "name": str(item.get("name") or item.get("filename") or ""),
                    "rank": int(item.get("rank") or index),
                }
                for index, item in enumerate(files.get("results", []), start=1)
            ],
        }

    def publish_listing(self, listing_id: int) -> Mapping[str, Any]:
        return self.transport.patch_form(
            "{}/shops/{}/listings/{}".format(self.config.api_base_url, self.config.shop_id, listing_id),
            self.config.headers(),
            {"state": "active"},
        )


def _verified_upload_file(path: Path, artifact_hash: str, filename: str) -> UploadFile:
    if not filename or any(character in filename for character in ('"', "\r", "\n")):
        raise ValueError("Upload filename contains unsafe multipart characters.")
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags)
        try:
            details = os.fstat(descriptor)
            if not stat.S_ISREG(details.st_mode) or details.st_size > MAX_UPLOAD_BYTES:
                raise ValueError("Upload path must be a bounded regular file.")
            with os.fdopen(descriptor, "rb", closefd=False) as handle:
                content = handle.read(MAX_UPLOAD_BYTES + 1)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise ValueError("Upload path must be an existing non-symlink file.") from exc
    if len(content) > MAX_UPLOAD_BYTES:
        raise ValueError("Upload path exceeds the Etsy file-size limit.")
    if hashlib.sha256(content).hexdigest() != artifact_hash:
        raise ValueError("Upload file changed after release preflight.")
    return UploadFile(
        filename=filename,
        content=content,
        content_type=mimetypes.guess_type(filename)[0] or "application/octet-stream",
    )


def _money_string(value: object) -> str:
    if isinstance(value, Mapping):
        amount = int(value.get("amount", 0))
        divisor = int(value.get("divisor", 100)) or 100
        return "{:.2f}".format(amount / divisor)
    return str(value or "")


def _decode_attributes(
    configured: Mapping[str, Any],
    remote_values: object,
) -> Dict[str, str]:
    if not isinstance(remote_values, list):
        return {}
    remote_by_property = {
        int(item.get("property_id", 0)): item
        for item in remote_values
        if isinstance(item, Mapping)
    }
    resolved: Dict[str, str] = {}
    for attribute_name, values in configured.items():
        for value_name, raw_specification in values.items():
            specification = (
                raw_specification.to_dict()
                if hasattr(raw_specification, "to_dict")
                else dict(raw_specification)
            )
            remote = remote_by_property.get(int(specification["property_id"]))
            if remote is None:
                continue
            remote_ids = {int(item) for item in remote.get("value_ids", [])}
            if int(specification["value_id"]) in remote_ids:
                resolved[str(attribute_name)] = str(value_name)
                break
    return dict(sorted(resolved.items()))


def _multipart_body(
    boundary: str,
    fields: Mapping[str, str],
    files: Mapping[str, UploadFile],
) -> bytes:
    chunks = []
    for name, value in fields.items():
        chunks.extend(
            [
                "--{}\r\n".format(boundary).encode("ascii"),
                'Content-Disposition: form-data; name="{}"\r\n\r\n'.format(name).encode("utf-8"),
                str(value).encode("utf-8"),
                b"\r\n",
            ]
        )
    for field_name, upload in files.items():
        chunks.extend(
            [
                "--{}\r\n".format(boundary).encode("ascii"),
                'Content-Disposition: form-data; name="{}"; filename="{}"\r\n'.format(
                    field_name, upload.filename
                ).encode("utf-8"),
                "Content-Type: {}\r\n\r\n".format(upload.content_type).encode("ascii"),
                upload.content,
                b"\r\n",
            ]
        )
    chunks.append("--{}--\r\n".format(boundary).encode("ascii"))
    return b"".join(chunks)
