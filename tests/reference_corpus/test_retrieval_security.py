from __future__ import annotations

import pytest

from planner_generator.reference_corpus.ingestion import AccessStatus
from planner_generator.reference_corpus.ingestion import retrieval as retrieval_module
from planner_generator.reference_corpus.ingestion.retrieval import (
    PinnedHttpsRetriever,
    validate_public_https_url,
)


def test_public_https_url_policy_accepts_only_default_port_public_addresses() -> None:
    resolved = validate_public_https_url(
        "https://example.org/path",
        resolver=lambda host, port: ("93.184.216.34",),
    )

    assert resolved.host == "example.org"
    assert resolved.port == 443
    assert resolved.addresses == ("93.184.216.34",)


@pytest.mark.parametrize(
    "url, addresses",
    [
        ("http://example.org", ("93.184.216.34",)),
        ("file:///tmp/private", ()),
        ("https://user:pass@example.org", ("93.184.216.34",)),
        ("https://example.org:8443", ("93.184.216.34",)),
        ("https://example.org/path#fragment", ("93.184.216.34",)),
        ("https://localhost/path", ("127.0.0.1",)),
        ("https://example.org/path", ("10.0.0.1",)),
        ("https://example.org/path", ("93.184.216.34", "192.168.1.2")),
    ],
)
def test_public_https_url_policy_rejects_ssrf_targets(url: str, addresses: tuple[str, ...]) -> None:
    with pytest.raises(ValueError):
        validate_public_https_url(url, resolver=lambda host, port: addresses)


class StubPinnedRetriever(PinnedHttpsRetriever):
    def __init__(self, responses) -> None:
        super().__init__(resolver=lambda host, port: ("93.184.216.34",))
        self.responses = responses

    def _request(self, resolved, *, max_bytes: int, accept: str):
        del max_bytes, accept
        return self.responses[resolved.url]


def test_public_retriever_collects_bounded_raster_image_evidence() -> None:
    html = b"""
    <html><head><meta property="og:image" content="/hero.png"></head>
    <body>
      <img src="https://cdn.example.org/detail.jpg">
      <img src="/hero.png">
      <img src="data:image/png;base64,AAAA">
    </body></html>
    """
    retriever = StubPinnedRetriever(
        {
            "https://example.org/product": (
                200,
                {"content-type": "text/html"},
                html,
            ),
            "https://example.org/hero.png": (
                200,
                {"content-type": "image/png"},
                b"png-evidence",
            ),
            "https://cdn.example.org/detail.jpg": (
                200,
                {"content-type": "image/jpeg"},
                b"jpeg-evidence",
            ),
        }
    )

    result = retriever.retrieve(
        "https://example.org/product", max_bytes=1024, max_images=2
    )

    assert [image.url for image in result.images] == [
        "https://example.org/hero.png",
        "https://cdn.example.org/detail.jpg",
    ]
    assert [image.media_type for image in result.images] == [
        "image/png",
        "image/jpeg",
    ]
    assert [image.content for image in result.images] == [
        b"png-evidence",
        b"jpeg-evidence",
    ]


def test_public_retriever_handles_redirects_http_failures_and_media_types() -> None:
    retriever = StubPinnedRetriever(
        {
            "https://example.org/start": (302, {"location": "/final"}, b""),
            "https://example.org/final": (
                200,
                {"content-type": "application/xhtml+xml; charset=utf-8"},
                b"<html>ok</html>",
            ),
            "https://example.org/denied": (
                403,
                {"content-type": "text/plain"},
                b"denied",
            ),
            "https://example.org/json": (
                200,
                {"content-type": "application/json"},
                b"{}",
            ),
        }
    )

    redirected = retriever.retrieve(
        "https://example.org/start", max_bytes=1024, max_images=0
    )
    assert redirected.final_url == "https://example.org/final"
    denied = retriever.retrieve(
        "https://example.org/denied", max_bytes=1024, max_images=0
    )
    assert denied.access_status is AccessStatus.INACCESSIBLE
    assert denied.error == "source returned HTTP 403"
    with pytest.raises(ValueError, match="media type"):
        retriever.retrieve(
            "https://example.org/json", max_bytes=1024, max_images=0
        )
    with pytest.raises(ValueError, match="max_bytes"):
        retriever.retrieve("https://example.org/start", max_bytes=0, max_images=0)
    with pytest.raises(ValueError, match="max_images"):
        retriever.retrieve("https://example.org/start", max_bytes=1, max_images=-1)


@pytest.mark.parametrize(
    "response, message",
    [
        ((302, {}, b""), "Location"),
        ((302, {"location": "https://other.example/final"}, b""), "host"),
    ],
)
def test_public_retriever_rejects_unbounded_redirects(response, message: str) -> None:
    retriever = StubPinnedRetriever({"https://example.org/start": response})
    with pytest.raises(ValueError, match=message):
        retriever.retrieve(
            "https://example.org/start", max_bytes=1024, max_images=0
        )


def test_public_retriever_ignores_unsafe_or_unsupported_images() -> None:
    html = b"""
    <img src="https://example.org/vector.svg">
    <img src="https://localhost/private.png">
    <img src="https://example.org/missing.png">
    """
    retriever = StubPinnedRetriever(
        {
            "https://example.org/product": (
                200,
                {"content-type": "text/html"},
                html,
            ),
            "https://example.org/vector.svg": (
                200,
                {"content-type": "image/svg+xml"},
                b"<svg/>",
            ),
            "https://example.org/missing.png": (
                404,
                {"content-type": "image/png"},
                b"missing",
            ),
        }
    )

    result = retriever.retrieve(
        "https://example.org/product", max_bytes=1024, max_images=5
    )

    assert result.images == ()


class FakeResponse:
    def __init__(self, headers, body: bytes, status: int = 200) -> None:
        self._headers = headers
        self._body = body
        self.status = status

    def getheaders(self):
        return self._headers

    def read(self, amount: int) -> bytes:
        chunk = self._body[:amount]
        self._body = self._body[amount:]
        return chunk


class FakeConnection:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.closed = False
        self.request_args = None

    def request(self, *args, **kwargs) -> None:
        self.request_args = (args, kwargs)

    def getresponse(self) -> FakeResponse:
        return self.response

    def close(self) -> None:
        self.closed = True


def test_pinned_request_bounds_headers_and_body_without_opening_real_network(
    monkeypatch,
) -> None:
    response = FakeResponse(
        [("Content-Type", "text/html"), ("Content-Length", "2")], b"ok"
    )
    connection = FakeConnection(response)
    monkeypatch.setattr(
        retrieval_module.http.client,
        "HTTPSConnection",
        lambda *args, **kwargs: connection,
    )
    monkeypatch.setattr(
        retrieval_module.ssl, "create_default_context", lambda: object()
    )
    resolved = validate_public_https_url(
        "https://example.org/path", resolver=lambda host, port: ("93.184.216.34",)
    )

    status, headers, body = PinnedHttpsRetriever()._request(
        resolved, max_bytes=2, accept="text/html"
    )

    assert (status, headers["content-type"], body) == (200, "text/html", b"ok")
    assert connection.closed is True
    assert connection.request_args[1]["headers"]["Accept-Encoding"] == "identity"


@pytest.mark.parametrize(
    "headers, body, message",
    [
        ([("Content-Encoding", "gzip")], b"x", "compressed"),
        ([("Content-Length", "invalid")], b"x", "Content-Length"),
        ([("Content-Length", "4")], b"xxxx", "content"),
    ],
)
def test_pinned_request_rejects_unsafe_response_bounds(
    monkeypatch, headers, body: bytes, message: str
) -> None:
    connection = FakeConnection(FakeResponse(headers, body))
    monkeypatch.setattr(
        retrieval_module.http.client,
        "HTTPSConnection",
        lambda *args, **kwargs: connection,
    )
    monkeypatch.setattr(
        retrieval_module.ssl, "create_default_context", lambda: object()
    )
    resolved = validate_public_https_url(
        "https://example.org/path", resolver=lambda host, port: ("93.184.216.34",)
    )

    with pytest.raises(ValueError, match=message):
        PinnedHttpsRetriever()._request(
            resolved, max_bytes=2, accept="text/html"
        )
    assert connection.closed is True


def test_header_and_body_helpers_enforce_limits() -> None:
    with pytest.raises(ValueError, match="too many"):
        retrieval_module._bounded_headers([("x", "y")] * 101)
    with pytest.raises(ValueError, match="content.*limit"):
        retrieval_module._read_bounded(FakeResponse([], b"too long"), 2)
    assert retrieval_module._discover_image_urls(
        b"\xff", base_url="https://example.org", limit=1
    ) == ()
