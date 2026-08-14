from __future__ import annotations

from pathlib import Path

import pytest

from planner_generator.reference_corpus import load_reference_corpus
from planner_generator.reference_corpus.analysis.patterns import synthesize_patterns
from planner_generator.reference_corpus.ingestion import ReferenceIngestionService
from planner_generator.reference_corpus.registry import (
    ReferenceRegistry,
    validate_generated_reference_documents,
    write_reference_documents,
    write_reference_registry,
)
from .test_ingestion import StaticRetriever, _accessible


FIXTURES = Path(__file__).parent / "fixtures"


def _registry() -> ReferenceRegistry:
    corpus = load_reference_corpus(FIXTURES / "phase2_sources.yaml")
    responses = {
        source.url: _accessible(
            source.url,
            "etsy_listing.html" if source.source_type == "etsy-listing" else "public_product.html",
        )
        for source in corpus.sources
    }
    return ReferenceRegistry.ingest_corpus(
        corpus,
        ReferenceIngestionService(StaticRetriever(responses)),
        retrieved_on="2026-08-03",
    )


def test_shared_and_niche_patterns_are_hash_bound_to_multiple_references() -> None:
    registry = _registry()
    patterns = synthesize_patterns(registry.records)

    assert patterns.shared
    assert all(len(pattern.source_ids) >= 2 for pattern in patterns.shared)
    assert patterns.niche_specific
    assert all(pattern.source_ids for pattern in patterns.niche_specific)
    assert all(pattern.principle and pattern.pattern_id for pattern in patterns.all_patterns)


def test_all_four_reference_documents_are_generated_deterministically_from_registry(tmp_path: Path) -> None:
    registry = _registry()
    patterns = synthesize_patterns(registry.records)

    first = write_reference_documents(registry, patterns, tmp_path, generated_on="2026-08-03")
    first_payloads = {path.name: path.read_text(encoding="utf-8") for path in first}
    second = write_reference_documents(registry, patterns, tmp_path, generated_on="2026-08-03")

    assert {path.name for path in first} == {
        "reference_corpus.md",
        "reference_matrix.md",
        "commercial_patterns.md",
        "atelier_aurelia_quality_standard.md",
    }
    assert {path.name: path.read_text(encoding="utf-8") for path in second} == first_payloads
    assert all("Generated from registry SHA-256: {}".format(registry.sha256) in text for text in first_payloads.values())
    assert all("[ref:" in text for text in first_payloads.values())
    assert "Content SHA-256" in first_payloads["reference_corpus.md"]
    assert "Reference image evidence" in first_payloads["reference_corpus.md"]
    assert "## Product observations" in first_payloads["reference_matrix.md"]
    assert "## Campaign observations" in first_payloads["reference_matrix.md"]
    assert "Product facts and campaign presentation remain separate" in first_payloads[
        "reference_matrix.md"
    ]
    validate_generated_reference_documents(registry, tmp_path)


def test_generated_document_freshness_detects_manual_or_stale_edits(tmp_path: Path) -> None:
    registry = _registry()
    write_reference_documents(
        registry, synthesize_patterns(registry.records), tmp_path, generated_on="2026-08-03"
    )
    matrix = tmp_path / "reference_matrix.md"
    matrix.write_text(matrix.read_text(encoding="utf-8") + "\nmanual disconnected note\n", encoding="utf-8")

    with pytest.raises(ValueError, match="generated|fresh|digest"):
        validate_generated_reference_documents(registry, tmp_path)


def test_generated_registry_and_docs_reject_symlinked_output_components(
    tmp_path: Path,
) -> None:
    registry = _registry()
    outside = tmp_path / "outside"
    outside.mkdir()
    linked = tmp_path / "linked"
    linked.symlink_to(outside, target_is_directory=True)

    with pytest.raises(ValueError, match="symlink"):
        write_reference_registry(registry, linked / "registry.json")
    with pytest.raises(ValueError, match="symlink"):
        write_reference_documents(
            registry,
            synthesize_patterns(registry.records),
            linked / "docs",
            generated_on="2026-08-03",
        )
    assert list(outside.iterdir()) == []
