"""Direct, pinned public-HTTPS retrieval for reference ingestion.

This is the only reference-corpus module allowed to import networking
primitives. It deliberately bypasses ambient proxy, cookie, and credential
state by constructing a direct TLS connection to a prevalidated public IP.
"""

from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Callable, Iterable, Optional, Sequence, Tuple
from urllib.parse import urljoin, urlsplit

from . import RetrievedContent, RetrievedImage
from ..models import AccessStatus


Resolver = Callable[[str, int], Sequence[str]]


@dataclass(frozen=True)
class ResolvedPublicUrl:
    url: str
    host: str
    port: int
    addresses: Tuple[str, ...]
    request_target: str


def validate_public_https_url(
    url: str, *, resolver: Optional[Resolver] = None
) -> ResolvedPublicUrl:
    """Resolve and pin an HTTPS URL only when every address is public."""

    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError as error:
        raise ValueError("invalid reference URL") from error
    if parsed.scheme.lower() != "https":
        raise ValueError("reference URL must use https")
    if not parsed.hostname or parsed.username is not None or parsed.password is not None:
        raise ValueError("reference URL must have a host and no user information")
    if parsed.fragment:
        raise ValueError("reference URL fragments are not allowed")
    if port not in {None, 443}:
        raise ValueError("reference URL must use the default HTTPS port")
    host = parsed.hostname.lower().rstrip(".")
    if host == "localhost" or host.endswith(".localhost"):
        raise ValueError("localhost is not a public reference host")
    resolved = tuple((resolver or _resolve_public_host)(host, 443))
    if not resolved:
        raise ValueError("reference host did not resolve")
    addresses = tuple(dict.fromkeys(resolved))
    for address in addresses:
        try:
            parsed_address = ipaddress.ip_address(address)
        except ValueError as error:
            raise ValueError("resolver returned an invalid IP address") from error
        if not parsed_address.is_global:
            raise ValueError("reference host resolved to a non-public address")
    target = parsed.path or "/"
    if parsed.query:
        target += "?" + parsed.query
    return ResolvedPublicUrl(
        url=url,
        host=host,
        port=443,
        addresses=addresses,
        request_target=target,
    )


class PinnedHttpsRetriever:
    """Small direct retriever with DNS pinning and strict response bounds."""

    def __init__(
        self,
        *,
        resolver: Optional[Resolver] = None,
        timeout_seconds: float = 10.0,
        max_redirects: int = 3,
        allowed_redirect_hosts: Iterable[str] = (),
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if not 0 <= max_redirects <= 5:
            raise ValueError("max_redirects must be between zero and five")
        self._resolver = resolver
        self._timeout_seconds = timeout_seconds
        self._max_redirects = max_redirects
        self._allowed_redirect_hosts = frozenset(
            host.lower().rstrip(".") for host in allowed_redirect_hosts
        )

    def retrieve(
        self, url: str, *, max_bytes: int, max_images: int
    ) -> RetrievedContent:
        if not isinstance(max_bytes, int) or max_bytes <= 0:
            raise ValueError("max_bytes must be a positive integer")
        if not isinstance(max_images, int) or max_images < 0:
            raise ValueError("max_images must be a non-negative integer")
        initial = validate_public_https_url(url, resolver=self._resolver)
        current = initial
        for redirect_count in range(self._max_redirects + 1):
            status, headers, body = self._request(
                current,
                max_bytes=max_bytes,
                accept="text/html,application/xhtml+xml",
            )
            if status in {301, 302, 303, 307, 308}:
                if redirect_count >= self._max_redirects:
                    raise ValueError("reference redirect limit exceeded")
                location = headers.get("location")
                if not location:
                    raise ValueError("reference redirect omitted Location")
                next_url = validate_public_https_url(
                    urljoin(current.url, location), resolver=self._resolver
                )
                if (
                    next_url.host != initial.host
                    and next_url.host not in self._allowed_redirect_hosts
                ):
                    raise ValueError("reference redirect host is not approved")
                current = next_url
                continue
            media_type = headers.get("content-type", "").split(";", 1)[0].strip().lower()
            if 200 <= status < 300:
                if media_type not in {"text/html", "application/xhtml+xml"}:
                    raise ValueError("reference response has an unsupported media type")
                images = self._retrieve_images(
                    body,
                    base_url=current.url,
                    max_bytes=max_bytes,
                    max_images=max_images,
                )
                return RetrievedContent(
                    access_status=AccessStatus.ACCESSIBLE,
                    final_url=current.url,
                    status_code=status,
                    media_type=media_type,
                    content=body,
                    images=images,
                    error=None,
                )
            return RetrievedContent(
                access_status=AccessStatus.INACCESSIBLE,
                final_url=current.url,
                status_code=status,
                media_type=media_type or None,
                content=b"",
                images=(),
                error="source returned HTTP {}".format(status),
            )
        raise AssertionError("redirect loop exited unexpectedly")

    def _request(
        self, resolved: ResolvedPublicUrl, *, max_bytes: int, accept: str
    ) -> Tuple[int, dict[str, str], bytes]:
        context = ssl.create_default_context()
        connection = http.client.HTTPSConnection(
            resolved.host,
            resolved.port,
            timeout=self._timeout_seconds,
            context=context,
        )
        pinned_address = resolved.addresses[0]

        def connect_pinned(
            address: Tuple[str, int],
            timeout: object = socket._GLOBAL_DEFAULT_TIMEOUT,
            source_address: Optional[Tuple[str, int]] = None,
        ) -> socket.socket:
            del address
            return socket.create_connection(
                (pinned_address, resolved.port),
                timeout=timeout,
                source_address=source_address,
            )

        connection._create_connection = connect_pinned  # type: ignore[attr-defined]
        try:
            connection.request(
                "GET",
                resolved.request_target,
                headers={
                    "Accept": accept,
                    "Accept-Encoding": "identity",
                    "Connection": "close",
                    "User-Agent": "planner-generator-reference-ingestion/1.0",
                },
            )
            response = connection.getresponse()
            headers = _bounded_headers(response.getheaders())
            encoding = headers.get("content-encoding", "identity").lower()
            if encoding not in {"", "identity"}:
                raise ValueError("compressed reference responses are not accepted")
            declared_length = headers.get("content-length")
            if declared_length is not None:
                try:
                    declared_bytes = int(declared_length)
                except ValueError as error:
                    raise ValueError("invalid reference Content-Length") from error
                if declared_bytes < 0 or declared_bytes > max_bytes:
                    raise ValueError("reference content exceeds configured content byte limit")
            body = _read_bounded(response, max_bytes)
            return response.status, headers, body
        finally:
            connection.close()

    def _retrieve_images(
        self,
        html: bytes,
        *,
        base_url: str,
        max_bytes: int,
        max_images: int,
    ) -> Tuple[RetrievedImage, ...]:
        if max_images == 0:
            return ()
        urls = _discover_image_urls(html, base_url=base_url, limit=max_images)
        images = []
        for image_url in urls:
            try:
                image = self._retrieve_image(image_url, max_bytes=max_bytes)
            except (OSError, ValueError, http.client.HTTPException):
                continue
            if image is not None:
                images.append(image)
        return tuple(images)

    def _retrieve_image(
        self, url: str, *, max_bytes: int
    ) -> Optional[RetrievedImage]:
        initial = validate_public_https_url(url, resolver=self._resolver)
        current = initial
        for redirect_count in range(self._max_redirects + 1):
            status, headers, body = self._request(
                current,
                max_bytes=max_bytes,
                accept="image/png,image/jpeg,image/webp",
            )
            if status in {301, 302, 303, 307, 308}:
                if redirect_count >= self._max_redirects:
                    return None
                location = headers.get("location")
                if not location:
                    return None
                next_url = validate_public_https_url(
                    urljoin(current.url, location), resolver=self._resolver
                )
                if (
                    next_url.host != initial.host
                    and next_url.host not in self._allowed_redirect_hosts
                ):
                    return None
                current = next_url
                continue
            media_type = headers.get("content-type", "").split(";", 1)[0].strip().lower()
            if 200 <= status < 300 and media_type in {
                "image/jpeg",
                "image/png",
                "image/webp",
            } and body:
                return RetrievedImage(
                    url=current.url,
                    media_type=media_type,
                    content=body,
                )
            return None
        return None


class _ImageUrlExtractor(HTMLParser):
    def __init__(self, base_url: str, limit: int) -> None:
        super().__init__(convert_charrefs=True)
        self._base_url = base_url
        self._limit = limit
        self.urls: list[str] = []

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, Optional[str]]]
    ) -> None:
        if len(self.urls) >= self._limit:
            return
        values = {name.lower(): value for name, value in attrs if value is not None}
        candidate = None
        if tag.lower() == "img":
            candidate = values.get("src")
        elif tag.lower() == "meta" and values.get("property", "").lower() in {
            "og:image",
            "og:image:secure_url",
            "twitter:image",
        }:
            candidate = values.get("content")
        if not candidate:
            return
        absolute = urljoin(self._base_url, candidate)
        if urlsplit(absolute).scheme.lower() != "https" or absolute in self.urls:
            return
        self.urls.append(absolute)


def _discover_image_urls(html: bytes, *, base_url: str, limit: int) -> Tuple[str, ...]:
    try:
        text = html.decode("utf-8")
    except UnicodeDecodeError:
        return ()
    parser = _ImageUrlExtractor(base_url, limit)
    parser.feed(text)
    parser.close()
    return tuple(parser.urls)


def _resolve_public_host(host: str, port: int) -> Tuple[str, ...]:
    addresses = []
    for family, _socket_type, _protocol, _canonical, socket_address in socket.getaddrinfo(
        host, port, type=socket.SOCK_STREAM
    ):
        if family not in {socket.AF_INET, socket.AF_INET6}:
            continue
        addresses.append(socket_address[0])
    return tuple(dict.fromkeys(addresses))


def _bounded_headers(
    pairs: Sequence[Tuple[str, str]], *, max_count: int = 100, max_chars: int = 32_768
) -> dict[str, str]:
    if len(pairs) > max_count:
        raise ValueError("reference response contains too many headers")
    total = sum(len(name) + len(value) for name, value in pairs)
    if total > max_chars:
        raise ValueError("reference response headers exceed configured limit")
    return {name.lower(): value for name, value in pairs}


def _read_bounded(response: http.client.HTTPResponse, max_bytes: int) -> bytes:
    chunks = []
    total = 0
    while True:
        chunk = response.read(min(64 * 1024, max_bytes - total + 1))
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise ValueError("reference content exceeds configured content byte limit")
        chunks.append(chunk)
    return b"".join(chunks)


__all__ = [
    "PinnedHttpsRetriever",
    "ResolvedPublicUrl",
    "validate_public_https_url",
]
