from __future__ import annotations

from pathlib import Path

import pytest

from planner_generator.reference_corpus import load_reference_corpus
from planner_generator.reference_corpus.ingestion import (
    ReferenceIngestionService,
    RetrievedContent,
    RetrievedImage,
    select_adapter,
)
from planner_generator.reference_corpus.models import AccessStatus, SourceKind
from planner_generator.reference_corpus.registry import ReferenceRegistry


FIXTURES = Path(__file__).parent / "fixtures"
SOURCES = FIXTURES / "phase2_sources.yaml"


class StaticRetriever:
    def __init__(self, responses):
        self.responses = dict(responses)
        self.requested_urls = []

    def retrieve(self, url: str, *, max_bytes: int, max_images: int) -> RetrievedContent:
        self.requested_urls.append(url)
        return self.responses[url]


def _accessible(url: str, html_name: str) -> RetrievedContent:
    html = (FIXTURES / html_name).read_bytes()
    return RetrievedContent(
        access_status=AccessStatus.ACCESSIBLE,
        final_url=url,
        status_code=200,
        media_type="text/html",
        content=html,
        images=(
            RetrievedImage(
                url="https://images.example/reference.jpg",
                media_type="image/jpeg",
                content=b"reference-image-bytes",
            ),
        ),
        error=None,
    )


@pytest.mark.parametrize(
    "url, source_type, expected",
    [
        ("https://www.etsy.com/listing/123/example", None, SourceKind.ETSY_LISTING),
        ("https://www.etsy.com/shop/Example", None, SourceKind.ETSY_SHOP),
        ("https://www.pinterest.com/pin/123/", None, SourceKind.PINTEREST),
        ("https://pin.it/example", None, SourceKind.PINTEREST),
        ("https://example.org/product", "public-product-page", SourceKind.PUBLIC_PRODUCT_PAGE),
        ("https://example.org/editorial", "visual-reference", SourceKind.VISUAL_REFERENCE),
        ("https://example.org/policy", "marketplace-policy", SourceKind.PUBLIC_DOCUMENT),
    ],
)
def test_source_adapter_selection_is_data_driven(url: str, source_type: str | None, expected: SourceKind) -> None:
    assert select_adapter(url, source_type=source_type).kind is expected


def test_ingestion_hashes_content_and_images_and_separates_product_from_campaign() -> None:
    source = load_reference_corpus(SOURCES).source("etsy-listing-planner")
    retriever = StaticRetriever({source.url: _accessible(source.url, "etsy_listing.html")})

    record = ReferenceIngestionService(retriever).ingest(source, retrieved_on="2026-08-03")

    assert record.source_kind is SourceKind.ETSY_LISTING
    assert record.retrieval.access_status is AccessStatus.ACCESSIBLE
    assert len(record.retrieval.content_sha256) == 64
    assert record.retrieval.content_size_bytes > 100
    assert len(record.retrieval.image_evidence) == 1
    assert len(record.retrieval.image_evidence[0].sha256) == 64
    assert "daily" in record.product.page_families
    assert record.product.modality == "digital_planner"
    assert record.campaign.hero_strategy
    assert record.campaign.carousel_strategy
    assert record.product != record.campaign
    serialized = str(record.to_dict())
    assert "reference-image-bytes" not in serialized
    assert "Everything you need to reset your life" not in record.reusable_principles
    assert "Do not copy source wording or imagery." in record.prohibited_elements


def test_inaccessible_source_escalates_cleanly_without_analysis() -> None:
    source = load_reference_corpus(SOURCES).source("pinterest-reference-board")
    response = RetrievedContent(
        access_status=AccessStatus.INACCESSIBLE,
        final_url=source.url,
        status_code=403,
        media_type=None,
        content=b"",
        images=(),
        error="source denied automated access",
    )

    record = ReferenceIngestionService(StaticRetriever({source.url: response})).ingest(
        source, retrieved_on="2026-08-03"
    )

    assert record.requires_review is True
    assert record.product.is_empty is True
    assert record.campaign.is_empty is True
    assert record.extraction_confidence == 0.0
    assert "source denied automated access" in (record.retrieval.error or "")


def test_policy_and_standard_documents_never_become_commercial_patterns() -> None:
    source = load_reference_corpus(
        Path(__file__).resolve().parents[2] / "specs" / "references" / "sources.yaml"
    ).source("etsy-seller-policy")
    retriever = StaticRetriever(
        {source.url: _accessible(source.url, "public_product.html")}
    )

    record = ReferenceIngestionService(retriever).ingest(
        source, retrieved_on="2026-08-03"
    )

    assert record.source_kind is SourceKind.PUBLIC_DOCUMENT
    assert record.product.is_empty
    assert record.campaign.is_empty
    assert record.reusable_principles == ()


def test_registry_ingests_every_configured_url_without_adapter_code_changes() -> None:
    corpus = load_reference_corpus(SOURCES)
    responses = {
        source.url: _accessible(
            source.url,
            "etsy_listing.html" if source.source_type == "etsy-listing" else "public_product.html",
        )
        for source in corpus.sources
    }
    retriever = StaticRetriever(responses)

    registry = ReferenceRegistry.ingest_corpus(
        corpus,
        ReferenceIngestionService(retriever),
        retrieved_on="2026-08-03",
    )

    assert registry.source_ids == corpus.source_ids
    assert tuple(retriever.requested_urls) == tuple(source.url for source in corpus.sources)


def test_ingestion_rejects_oversized_content_and_excess_images() -> None:
    source = load_reference_corpus(SOURCES).sources[0]
    oversized = RetrievedContent(
        access_status=AccessStatus.ACCESSIBLE,
        final_url=source.url,
        status_code=200,
        media_type="text/html",
        content=b"x" * 33,
        images=tuple(
            RetrievedImage("https://images.example/{}.jpg".format(index), "image/jpeg", b"x")
            for index in range(3)
        ),
        error=None,
    )

    with pytest.raises(ValueError, match="content.*limit"):
        ReferenceIngestionService(StaticRetriever({source.url: oversized}), max_content_bytes=32).ingest(
            source, retrieved_on="2026-08-03"
        )
    with pytest.raises(ValueError, match="image.*limit"):
        ReferenceIngestionService(
            StaticRetriever({source.url: oversized}), max_content_bytes=64, max_images=2
        ).ingest(source, retrieved_on="2026-08-03")
