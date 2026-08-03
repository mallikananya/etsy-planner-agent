import json
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from planner_generator.reference_corpus import (
    ReferenceCorpus,
    ReferenceSource,
    ReferenceValidationError,
    load_reference_corpus,
)


ROOT = Path(__file__).parents[2]
SOURCES_PATH = ROOT / "specs" / "references" / "sources.yaml"


def test_bundled_reference_corpus_is_data_driven_and_immutable() -> None:
    corpus = load_reference_corpus(SOURCES_PATH)

    assert len(corpus.sources) >= 8
    assert {topic for source in corpus.sources for topic in source.topics} >= {
        "pdf-accessibility",
        "etsy-policy",
        "json-schema",
        "print-standards",
    }
    with pytest.raises(FrozenInstanceError):
        corpus.schema_version = "2.0"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        corpus.sources[0].title = "changed"  # type: ignore[misc]


def test_new_source_url_can_be_added_through_yaml_without_code_changes(tmp_path: Path) -> None:
    source_file = tmp_path / "sources.yaml"
    source_file.write_text(
        """
schema_version: "1.0"
sources:
  - source_id: "new-authority"
    title: "New Authority"
    url: "https://example.org/new-guidance"
    publisher: "Example Standards Body"
    source_type: "standard-guidance"
    accessed_on: "2026-08-03"
    topics:
      - "print-standards"
    usage_notes: "A newly configured public reference."
    license_notes: "Public example page."
""".strip(),
        encoding="utf-8",
    )

    corpus = load_reference_corpus(source_file)

    assert corpus.sources[0].source_id == "new-authority"
    assert corpus.sources[0].url == "https://example.org/new-guidance"


@pytest.mark.parametrize(
    "sources",
    [
        (
            ReferenceSource("same", "One", "https://example.org/one", "Authority", "guidance", "2026-08-03", ("topic",), "Summary", "Public page"),
            ReferenceSource("same", "Two", "https://example.org/two", "Authority", "guidance", "2026-08-03", ("topic",), "Summary", "Public page"),
        ),
        (
            ReferenceSource("one", "One", "https://example.org/same", "Authority", "guidance", "2026-08-03", ("topic",), "Summary", "Public page"),
            ReferenceSource("two", "Two", "https://example.org/same", "Authority", "guidance", "2026-08-03", ("topic",), "Summary", "Public page"),
        ),
    ],
)
def test_reference_corpus_rejects_duplicate_ids_and_urls(
    sources: tuple[ReferenceSource, ReferenceSource]
) -> None:
    with pytest.raises(ReferenceValidationError, match="Duplicate"):
        ReferenceCorpus(schema_version="1.0", sources=sources)


@pytest.mark.parametrize("url", ["file:///tmp/reference.pdf", "http://example.org"])
def test_reference_source_requires_a_public_https_url(url: str) -> None:
    with pytest.raises(ReferenceValidationError, match="https"):
        ReferenceSource(
            source_id="local-file",
            title="Local file",
            url=url,
            publisher="Unknown",
            source_type="guidance",
            accessed_on="2026-08-03",
            topics=("print-standards",),
            usage_notes="Not a public URL.",
            license_notes="Unknown.",
        )


def test_reference_source_id_is_safe_for_generated_citations() -> None:
    with pytest.raises(ReferenceValidationError, match="source_id"):
        ReferenceSource(
            source_id="bad] [ref:injected",
            title="Unsafe ID",
            url="https://example.org/reference",
            publisher="Example",
            source_type="guidance",
            accessed_on="2026-08-03",
            topics=("topic",),
            usage_notes="Reference only.",
            license_notes="Do not copy.",
        )


def test_minimal_yaml_loader_rejects_executable_yaml_tags(tmp_path: Path) -> None:
    source_file = tmp_path / "unsafe.yaml"
    source_file.write_text(
        'schema_version: "1.0"\nsources: !!python/object/apply:os.system ["echo unsafe"]\n',
        encoding="utf-8",
    )

    with pytest.raises(ReferenceValidationError, match="unsafe|Unsupported"):
        load_reference_corpus(source_file)


def test_json_compatible_yaml_and_model_round_trip(tmp_path: Path) -> None:
    original = load_reference_corpus(SOURCES_PATH)
    source_file = tmp_path / "sources.yaml"
    source_file.write_text(json.dumps(original.to_dict()), encoding="utf-8")

    reloaded = load_reference_corpus(source_file)

    assert reloaded == original
    assert reloaded.source(reloaded.source_ids[0]).id == reloaded.source_ids[0]
    with pytest.raises(KeyError):
        reloaded.source("not-known")


@pytest.mark.parametrize(
    "content",
    [
        "",
        'schema_version: "1.0"\nsources:\n   - bad-indent\n',
        'schema_version: "1.0"\nsources:\n\t- source_id: bad\n',
    ],
)
def test_loader_rejects_empty_or_malformed_yaml(tmp_path: Path, content: str) -> None:
    source_file = tmp_path / "malformed.yaml"
    source_file.write_text(content, encoding="utf-8")

    with pytest.raises(ReferenceValidationError):
        load_reference_corpus(source_file)
