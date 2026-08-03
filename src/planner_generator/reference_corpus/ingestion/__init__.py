"""Injected, bounded Phase 2 reference ingestion."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Optional, Protocol, Sequence, Tuple

from .base import ReferenceAdapter
from .etsy_listing import EtsyListingAdapter
from .etsy_shop import EtsyShopAdapter
from .pinterest import PinterestAdapter
from .public_page import (
    PublicDocumentAdapter,
    PublicProductPageAdapter,
    VisualReferenceAdapter,
)
from ..models import (
    AccessStatus,
    CampaignObservation,
    ImageEvidence,
    ProductObservation,
    ReferenceRecord,
    ReferenceSource,
    RetrievalEvidence,
    SourceKind,
)


@dataclass(frozen=True)
class RetrievedImage:
    """Ephemeral retrieved image bytes, discarded after evidence hashing."""

    url: str
    media_type: str
    content: bytes

    def __post_init__(self) -> None:
        if not isinstance(self.content, bytes):
            raise TypeError("retrieved image content must be bytes")


@dataclass(frozen=True)
class RetrievedContent:
    """Ephemeral retrieval result supplied by an injected retriever."""

    access_status: AccessStatus
    final_url: str
    status_code: Optional[int]
    media_type: Optional[str]
    content: bytes
    images: Sequence[RetrievedImage]
    error: Optional[str]

    def __post_init__(self) -> None:
        object.__setattr__(self, "access_status", AccessStatus(self.access_status))
        if not isinstance(self.content, bytes):
            raise TypeError("retrieved content must be bytes")
        object.__setattr__(self, "images", tuple(self.images))


class Retriever(Protocol):
    def retrieve(
        self, url: str, *, max_bytes: int, max_images: int
    ) -> RetrievedContent:
        """Retrieve bounded content without exposing ambient credentials."""


class ReferenceIngestionService:
    """Hash, analyze, and discard retrieved reference bytes."""

    def __init__(
        self,
        retriever: Retriever,
        *,
        max_content_bytes: int = 2_000_000,
        max_images: int = 20,
        max_image_bytes: int = 10_000_000,
        max_extracted_text_chars: int = 100_000,
    ) -> None:
        for name, value in (
            ("max_content_bytes", max_content_bytes),
            ("max_images", max_images),
            ("max_image_bytes", max_image_bytes),
            ("max_extracted_text_chars", max_extracted_text_chars),
        ):
            if not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        self._retriever = retriever
        self._max_content_bytes = max_content_bytes
        self._max_images = max_images
        self._max_image_bytes = max_image_bytes
        self._max_extracted_text_chars = max_extracted_text_chars

    def ingest(self, source: ReferenceSource, *, retrieved_on: str) -> ReferenceRecord:
        adapter = select_adapter(source.url, source_type=source.source_type)
        try:
            retrieved = self._retriever.retrieve(
                source.url,
                max_bytes=self._max_content_bytes,
                max_images=self._max_images,
            )
        except Exception as error:
            retrieved = RetrievedContent(
                access_status=AccessStatus.INACCESSIBLE,
                final_url=source.url,
                status_code=None,
                media_type=None,
                content=b"",
                images=(),
                error="retrieval failed: {}: {}".format(
                    type(error).__name__, str(error)[:400]
                ),
            )
        self._validate_bounds(retrieved)
        image_evidence = tuple(self._image_evidence(image) for image in retrieved.images)
        content_digest = (
            hashlib.sha256(retrieved.content).hexdigest()
            if retrieved.content
            else None
        )
        evidence = RetrievalEvidence(
            requested_url=source.url,
            final_url=retrieved.final_url,
            retrieved_on=retrieved_on,
            access_status=retrieved.access_status,
            status_code=retrieved.status_code,
            media_type=retrieved.media_type,
            content_sha256=content_digest,
            content_size_bytes=len(retrieved.content),
            image_evidence=image_evidence,
            error=retrieved.error,
        )
        if retrieved.access_status is AccessStatus.INACCESSIBLE:
            return ReferenceRecord(
                source_id=source.source_id,
                source_kind=adapter.kind,
                retrieval=evidence,
                product=ProductObservation(),
                campaign=CampaignObservation(),
                extraction_confidence=0.0,
                reusable_principles=(),
                prohibited_elements=("Do not copy source wording or imagery.",),
                topics=source.topics,
            )

        text = _extract_text(
            retrieved.content,
            media_type=retrieved.media_type,
            max_chars=self._max_extracted_text_chars,
        )
        return ReferenceRecord(
            source_id=source.source_id,
            source_kind=adapter.kind,
            retrieval=evidence,
            product=adapter.analyze_product(text),
            campaign=adapter.analyze_campaign(text),
            extraction_confidence=0.9 if text else 0.25,
            reusable_principles=_principles_for(adapter.kind),
            prohibited_elements=("Do not copy source wording or imagery.",),
            topics=source.topics,
        )

    def _validate_bounds(self, retrieved: RetrievedContent) -> None:
        if len(retrieved.content) > self._max_content_bytes:
            raise ValueError("retrieved content exceeds configured content byte limit")
        if len(retrieved.images) > self._max_images:
            raise ValueError("retrieved image count exceeds configured image limit")
        for image in retrieved.images:
            if len(image.content) > self._max_image_bytes:
                raise ValueError("retrieved image exceeds configured image byte limit")

    @staticmethod
    def _image_evidence(image: RetrievedImage) -> ImageEvidence:
        return ImageEvidence(
            url=image.url,
            media_type=image.media_type,
            sha256=hashlib.sha256(image.content).hexdigest(),
            size_bytes=len(image.content),
        )


def select_adapter(url: str, *, source_type: Optional[str] = None) -> ReferenceAdapter:
    """Select a source adapter from URL shape and data-configured source type."""

    host, path = _host_and_path(url)
    if host == "etsy.com" or host.endswith(".etsy.com"):
        if path.startswith("/listing/"):
            return EtsyListingAdapter()
        if path.startswith("/shop/") or host != "www.etsy.com":
            return EtsyShopAdapter()
    if host in {"pin.it", "pinterest.com", "www.pinterest.com"} or host.endswith(
        ".pinterest.com"
    ):
        return PinterestAdapter()
    normalized_type = (source_type or "").strip().lower().replace("_", "-")
    if normalized_type in {"public-product-page", "product-page"}:
        return PublicProductPageAdapter()
    if normalized_type in {"visual-reference", "generic-visual-reference"}:
        return VisualReferenceAdapter()
    if normalized_type in {
        "accessibility-techniques",
        "industry-guidance",
        "marketplace-policy",
        "standard-metadata",
        "technical-specification",
    }:
        return PublicDocumentAdapter()
    if normalized_type == "etsy-listing":
        return EtsyListingAdapter()
    if normalized_type == "etsy-shop":
        return EtsyShopAdapter()
    if normalized_type == "pinterest":
        return PinterestAdapter()
    # Any remaining configured HTTPS source is treated as a generic public page.
    # This is the data-driven extension point: adding a URL never requires a new
    # branch unless the source needs platform-specific extraction semantics.
    if host:
        return PublicProductPageAdapter()
    raise ValueError("No reference adapter configured for URL and source_type")


def _host_and_path(url: str) -> Tuple[str, str]:
    try:
        remainder = url.split("://", 1)[1]
    except IndexError as error:
        raise ValueError("reference URL must be absolute") from error
    authority, separator, path = remainder.partition("/")
    host = authority.rsplit("@", 1)[-1].split(":", 1)[0].lower().rstrip(".")
    return host, "/" + path if separator else "/"


class _BoundedTextExtractor(HTMLParser):
    def __init__(self, max_chars: int) -> None:
        super().__init__(convert_charrefs=True)
        self._max_chars = max_chars
        self._parts: list[str] = []
        self._length = 0
        self._ignored_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        if tag.lower() in {"script", "style", "noscript"}:
            self._ignored_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "noscript"} and self._ignored_depth:
            self._ignored_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._ignored_depth or self._length >= self._max_chars:
            return
        remaining = self._max_chars - self._length
        bounded = data[:remaining]
        self._parts.append(bounded)
        self._length += len(bounded)

    @property
    def text(self) -> str:
        return " ".join(" ".join(self._parts).split())


def _extract_text(content: bytes, *, media_type: Optional[str], max_chars: int) -> str:
    if media_type not in {"text/html", "application/xhtml+xml"}:
        raise ValueError("reference content media type must be HTML")
    try:
        decoded = content.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError("reference HTML must be valid UTF-8") from error
    parser = _BoundedTextExtractor(max_chars)
    parser.feed(decoded)
    parser.close()
    return parser.text


def _principles_for(kind: SourceKind) -> Tuple[str, ...]:
    common = (
        "Show representative inside pages.",
        "Use a clear visual hierarchy.",
    )
    specific = {
        SourceKind.ETSY_LISTING: "Sequence listing evidence from overview to detail.",
        SourceKind.ETSY_SHOP: "Keep product-family positioning coherent across a shop.",
        SourceKind.PINTEREST: "Use a legible focal point at discovery scale.",
        SourceKind.PUBLIC_PRODUCT_PAGE: "Explain product architecture before feature breadth.",
        SourceKind.VISUAL_REFERENCE: "Derive spacing and hierarchy principles without copying composition.",
        SourceKind.PUBLIC_DOCUMENT: "",
    }
    return () if kind is SourceKind.PUBLIC_DOCUMENT else common + (specific[kind],)


__all__ = [
    "ReferenceIngestionService",
    "RetrievedContent",
    "RetrievedImage",
    "Retriever",
    "select_adapter",
]
