from __future__ import annotations

import json
from pathlib import Path

import pytest

from planner_generator.reference_corpus import ReferenceCorpus, load_reference_corpus
from planner_generator.reference_corpus.ingestion.snapshots import SnapshotRetriever


FIXTURES = Path(__file__).parent / "fixtures"


def _one_source_corpus() -> ReferenceCorpus:
    source = load_reference_corpus(FIXTURES / "phase2_sources.yaml").sources[0]
    return ReferenceCorpus("1.0", (source,))


def test_snapshot_retriever_enforces_runtime_url_and_content_bounds(
    tmp_path: Path,
) -> None:
    corpus = _one_source_corpus()
    snapshot = tmp_path / "source.html"
    snapshot.write_text("<html>bounded snapshot</html>", encoding="utf-8")
    mapping = tmp_path / "map.json"
    mapping.write_text(
        json.dumps({corpus.source_ids[0]: snapshot.name}), encoding="utf-8"
    )
    retriever = SnapshotRetriever(corpus, mapping, tmp_path)

    result = retriever.retrieve(
        corpus.sources[0].url, max_bytes=1024, max_images=1
    )
    assert result.content == snapshot.read_bytes()
    with pytest.raises(ValueError, match="No configured"):
        retriever.retrieve(
            "https://example.org/not-configured", max_bytes=1024, max_images=1
        )
    with pytest.raises(ValueError, match="content limit"):
        retriever.retrieve(corpus.sources[0].url, max_bytes=1, max_images=1)


@pytest.mark.parametrize(
    "payload, message",
    [
        ("not-json", "UTF-8 JSON"),
        (json.dumps([]), "map source IDs"),
        (json.dumps({"unknown": "source.html"}), "exactly match"),
        (json.dumps({"etsy-listing-planner": "folder\\source.html"}), "POSIX"),
        (json.dumps({"etsy-listing-planner": "/absolute.html"}), "relative"),
        (json.dumps({"etsy-listing-planner": "missing.html"}), "escapes"),
    ],
)
def test_snapshot_map_rejects_malformed_or_unconfined_entries(
    tmp_path: Path, payload: str, message: str
) -> None:
    corpus = _one_source_corpus()
    (tmp_path / "source.html").write_text("<html></html>", encoding="utf-8")
    mapping = tmp_path / "map.json"
    mapping.write_text(payload, encoding="utf-8")

    with pytest.raises(ValueError, match=message):
        SnapshotRetriever(corpus, mapping, tmp_path)


def test_snapshot_retriever_rejects_missing_root_and_symlinked_map(
    tmp_path: Path,
) -> None:
    corpus = _one_source_corpus()
    with pytest.raises(ValueError, match="root"):
        SnapshotRetriever(corpus, tmp_path / "map.json", tmp_path / "missing")

    real_map = tmp_path / "real-map.json"
    real_map.write_text("{}", encoding="utf-8")
    linked_map = tmp_path / "linked-map.json"
    linked_map.symlink_to(real_map)
    with pytest.raises(ValueError, match="map"):
        SnapshotRetriever(corpus, linked_map, tmp_path)
