"""Immutable reference registry and deterministic generated documents."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Mapping, Sequence, Tuple

from .analysis.patterns import PatternSynthesis
from .errors import ReferenceValidationError
from .ingestion import ReferenceIngestionService
from .models import ReferenceCorpus, ReferenceRecord
from .validation import REQUIRED_REFERENCE_DOCS, extract_reference_ids


_REGISTRY_DIGEST = re.compile(
    r"^<!-- Generated from registry SHA-256: ([0-9a-f]{64}) -->$", re.MULTILINE
)
_CONTENT_DIGEST = re.compile(
    r"^<!-- Generated content SHA-256: ([0-9a-f]{64}) -->$", re.MULTILINE
)
MAX_REFERENCE_REGISTRY_BYTES = 5 * 1024 * 1024


@dataclass(frozen=True)
class ReferenceRegistry:
    records: Sequence[ReferenceRecord]

    def __post_init__(self) -> None:
        ordered = tuple(sorted(self.records, key=lambda item: item.source_id))
        if not ordered:
            raise ReferenceValidationError("Reference registry must not be empty")
        source_ids = tuple(item.source_id for item in ordered)
        if len(source_ids) != len(set(source_ids)):
            raise ReferenceValidationError("Reference registry source IDs must be unique")
        object.__setattr__(self, "records", ordered)

    @property
    def source_ids(self) -> Tuple[str, ...]:
        return tuple(item.source_id for item in self.records)

    @property
    def sha256(self) -> str:
        payload = json.dumps(
            [record.to_dict() for record in self.records],
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": "1.0",
            "registry_sha256": self.sha256,
            "records": [record.to_dict() for record in self.records],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ReferenceRegistry":
        expected = {"schema_version", "registry_sha256", "records"}
        if not isinstance(data, Mapping) or set(data) != expected:
            raise ReferenceValidationError(
                "Reference registry must contain schema_version, registry_sha256, and records"
            )
        if data["schema_version"] != "1.0" or not isinstance(data["records"], list):
            raise ReferenceValidationError("Invalid reference registry structure")
        registry = cls(tuple(ReferenceRecord.from_dict(item) for item in data["records"]))
        if data["registry_sha256"] != registry.sha256:
            raise ReferenceValidationError("Reference registry digest does not match its records")
        return registry

    @classmethod
    def ingest_corpus(
        cls,
        corpus: ReferenceCorpus,
        ingestor: ReferenceIngestionService,
        *,
        retrieved_on: str,
    ) -> "ReferenceRegistry":
        return cls(
            tuple(
                ingestor.ingest(source, retrieved_on=retrieved_on)
                for source in corpus.sources
            )
        )


def write_reference_documents(
    registry: ReferenceRegistry,
    patterns: PatternSynthesis,
    output_directory: Path,
    *,
    generated_on: str,
) -> Tuple[Path, ...]:
    """Atomically write all four corpus documents from one registry digest."""

    directory = Path(output_directory)
    _reject_symlink_components(directory)
    directory.mkdir(parents=True, exist_ok=True)
    _reject_symlink_components(directory)
    bodies = _document_bodies(registry, patterns)
    paths = []
    for filename in REQUIRED_REFERENCE_DOCS:
        body = bodies[filename].rstrip() + "\n"
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        text = (
            "<!-- Generated from registry SHA-256: {} -->\n"
            "<!-- Generated on: {} -->\n"
            "<!-- Generated content SHA-256: {} -->\n\n{}"
        ).format(registry.sha256, generated_on, digest, body)
        destination = directory / filename
        _atomic_write(destination, text)
        paths.append(destination)
    return tuple(paths)


def write_reference_registry(registry: ReferenceRegistry, path: Path) -> Path:
    """Atomically persist a closed registry with its independently verified digest."""

    if not isinstance(registry, ReferenceRegistry):
        raise TypeError("registry must be a ReferenceRegistry")
    destination = Path(path)
    _reject_symlink_components(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    _reject_symlink_components(destination)
    payload = json.dumps(
        registry.to_dict(), sort_keys=True, indent=2, ensure_ascii=True
    ) + "\n"
    _atomic_write(destination, payload)
    return destination


def load_reference_registry(path: Path) -> ReferenceRegistry:
    """Load and verify a bounded, non-symlink generated registry."""

    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise ReferenceValidationError(
            "Reference registry input must be a non-symlink regular file"
        )
    if source.stat().st_size > MAX_REFERENCE_REGISTRY_BYTES:
        raise ReferenceValidationError("Reference registry exceeds the byte limit")
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ReferenceValidationError(
            "Reference registry must contain valid UTF-8 JSON"
        ) from error
    return ReferenceRegistry.from_dict(payload)


def validate_registry_matches_corpus(
    corpus: ReferenceCorpus, registry: ReferenceRegistry
) -> None:
    """Reject stale registries whose source IDs or requested URLs changed."""

    if registry.source_ids != corpus.source_ids:
        raise ReferenceValidationError(
            "Reference registry source IDs do not match the configured corpus"
        )
    records = {record.source_id: record for record in registry.records}
    for source in corpus.sources:
        if records[source.source_id].retrieval.requested_url != source.url:
            raise ReferenceValidationError(
                "Reference registry is stale for source '{}'".format(source.source_id)
            )


def validate_generated_reference_documents(
    registry: ReferenceRegistry, docs_directory: Path
) -> None:
    """Reject missing, disconnected, manually changed, or stale generated docs."""

    directory = Path(docs_directory)
    for filename in REQUIRED_REFERENCE_DOCS:
        path = directory / filename
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            raise ReferenceValidationError(
                "Unable to read generated reference document '{}'".format(filename)
            ) from error
        registry_match = _REGISTRY_DIGEST.search(text)
        content_match = _CONTENT_DIGEST.search(text)
        if not registry_match or not content_match:
            raise ReferenceValidationError(
                "Generated reference document lacks freshness digest metadata"
            )
        if registry_match.group(1) != registry.sha256:
            raise ReferenceValidationError(
                "Generated reference document is stale for the current registry digest"
            )
        try:
            body = text.split("\n\n", 1)[1]
        except IndexError as error:
            raise ReferenceValidationError(
                "Generated reference document has invalid generated metadata"
            ) from error
        actual_digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        if actual_digest != content_match.group(1):
            raise ReferenceValidationError(
                "Generated reference document content digest does not match"
            )
        cited = extract_reference_ids(body)
        if not cited:
            raise ReferenceValidationError(
                "Generated reference document must contain source citations"
            )
        unknown = cited.difference(registry.source_ids)
        if unknown:
            raise ReferenceValidationError(
                "Generated reference document cites unknown sources: {}".format(
                    ", ".join(sorted(unknown))
                )
            )


def _document_bodies(
    registry: ReferenceRegistry, patterns: PatternSynthesis
) -> Dict[str, str]:
    return {
        "reference_corpus.md": _corpus_document(registry),
        "reference_matrix.md": _matrix_document(registry),
        "commercial_patterns.md": _patterns_document(patterns, registry),
        "atelier_aurelia_quality_standard.md": _quality_document(patterns, registry),
    }


def _corpus_document(registry: ReferenceRegistry) -> str:
    lines = ["# Reference Corpus", ""]
    for record in registry.records:
        retrieval = record.retrieval
        lines.extend(
            (
                "## {} [ref:{}]".format(record.source_id, record.source_id),
                "",
                "- Source kind: `{}`".format(record.source_kind.value),
                "- Requested URL: {}".format(retrieval.requested_url),
                "- Final URL: {}".format(retrieval.final_url),
                "- Retrieval: `{}` / HTTP `{}` / `{}` on `{}`".format(
                    retrieval.access_status.value,
                    retrieval.status_code if retrieval.status_code is not None else "none",
                    retrieval.media_type or "unknown media",
                    retrieval.retrieved_on,
                ),
                "- Content SHA-256: `{}` ({} bytes)".format(
                    retrieval.content_sha256 or "unavailable",
                    retrieval.content_size_bytes,
                ),
                "- Reference image evidence: {} hash-only record(s)".format(
                    len(retrieval.image_evidence)
                ),
                "- Product modality and architecture: `{}` / `{}`".format(
                    record.product.modality or "unavailable",
                    record.product.architecture or "unavailable",
                ),
                "- Product page families: {}".format(
                    _joined(record.product.page_families)
                ),
                "- Product navigation and formats: {} / {}".format(
                    _joined(record.product.navigation),
                    _joined(record.product.formats),
                ),
                "- Product breadth and proof: {} / functional: {} / compatibility: {}".format(
                    _joined(record.product.breadth),
                    _joined(record.product.functional_proof),
                    _joined(record.product.compatibility_proof),
                ),
                "- Campaign hierarchy and typography: {} / {}".format(
                    _joined(record.campaign.visual_hierarchy),
                    _joined(record.campaign.typography),
                ),
                "- Campaign density and coherence: `{}` / {}".format(
                    record.campaign.density or "not observed",
                    _joined(record.campaign.coherence),
                ),
                "- Campaign hero, carousel, and mockup: {} / {} / {}".format(
                    _joined(record.campaign.hero_strategy),
                    _joined(record.campaign.carousel_strategy),
                    _joined(record.campaign.mockup_logic),
                ),
                "- Campaign emotional and abundance proof: {} / {}".format(
                    _joined(record.campaign.emotional_proof),
                    _joined(record.campaign.abundance_proof),
                ),
                "- Extraction confidence: `{:.2f}`".format(record.extraction_confidence),
                "- Safe principles: {}".format(
                    "; ".join(record.reusable_principles) or "none pending review"
                ),
                "- Prohibited: {}".format("; ".join(record.prohibited_elements)),
                "- Retrieval escalation: {}".format(
                    retrieval.error or "none"
                ),
                "",
            )
        )
        for evidence in retrieval.image_evidence:
            lines.append(
                "  - Image `{}` — `{}` / {} bytes / `{}`".format(
                    evidence.sha256,
                    evidence.media_type,
                    evidence.size_bytes,
                    evidence.url,
                )
            )
        if retrieval.image_evidence:
            lines.append("")
    return "\n".join(lines)


def _matrix_document(registry: ReferenceRegistry) -> str:
    lines = [
        "# Reference Matrix",
        "",
        "Product facts and campaign presentation remain separate throughout extraction and synthesis.",
        "",
        "## Product observations",
        "",
        "| Source | Modality | Architecture | Page families | Navigation | Formats | Breadth | Functional proof | Compatibility proof | Confidence | Access |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for record in registry.records:
        lines.append(
            "| [ref:{0}] | {1} | {2} | {3} | {4} | {5} | {6} | {7} | {8} | {9:.2f} | {10} |".format(
                record.source_id,
                _matrix_value(record.product.modality),
                _matrix_value(record.product.architecture),
                _matrix_value(record.product.page_families),
                _matrix_value(record.product.navigation),
                _matrix_value(record.product.formats),
                _matrix_value(record.product.breadth),
                _matrix_value(record.product.functional_proof),
                _matrix_value(record.product.compatibility_proof),
                record.extraction_confidence,
                record.retrieval.access_status.value,
            )
        )
    lines.extend(
        (
            "",
            "## Campaign observations",
            "",
            "| Source | Visual hierarchy | Typography | Density | Coherence | Hero | Carousel | Mockup | Emotional proof | Abundance proof |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        )
    )
    for record in registry.records:
        lines.append(
            "| [ref:{0}] | {1} | {2} | {3} | {4} | {5} | {6} | {7} | {8} | {9} |".format(
                record.source_id,
                _matrix_value(record.campaign.visual_hierarchy),
                _matrix_value(record.campaign.typography),
                _matrix_value(record.campaign.density),
                _matrix_value(record.campaign.coherence),
                _matrix_value(record.campaign.hero_strategy),
                _matrix_value(record.campaign.carousel_strategy),
                _matrix_value(record.campaign.mockup_logic),
                _matrix_value(record.campaign.emotional_proof),
                _matrix_value(record.campaign.abundance_proof),
            )
        )
    return "\n".join(lines)


def _patterns_document(
    patterns: PatternSynthesis, registry: ReferenceRegistry
) -> str:
    lines = [
        "# Commercial Patterns",
        "",
        "Only conservative principles are synthesized. Source wording, imagery, branding, and composition remain prohibited.",
        "",
        "## Shared",
        "",
    ]
    lines.extend(_pattern_lines(patterns.shared))
    lines.extend(("", "## Niche-specific", ""))
    lines.extend(_pattern_lines(patterns.niche_specific))
    if not patterns.all_patterns:
        lines.append(
            "No accepted pattern yet; review configured evidence {}.".format(
                _all_citations(registry)
            )
        )
    return "\n".join(lines)


def _quality_document(
    patterns: PatternSynthesis, registry: ReferenceRegistry
) -> str:
    lines = [
        "# Atelier Aurelia Quality Standard",
        "",
        "Only independently composed implementations may apply these evidence-backed principles.",
        "",
        "## Evidence-backed principles",
        "",
    ]
    for pattern in patterns.all_patterns:
        lines.append(
            "- {} Evidence: {}".format(
                pattern.principle,
                " ".join("[ref:{}]".format(item) for item in pattern.source_ids),
            )
        )
    if not patterns.all_patterns:
        lines.append("- No accepted principles yet. {}".format(_all_citations(registry)))
    lines.extend(
        (
            "",
            "## Non-derivable boundaries",
            "",
            "- Reference wording, imagery, seller branding, and source composition are never reusable assets.",
            "- Inaccessible or low-confidence sources require review and contribute no derived pattern.",
            "- Product facts and campaign observations must remain separate.",
            "- Shared patterns require support from at least two accepted references; niche patterns retain exact source support.",
        )
    )
    return "\n".join(lines)


def _joined(values: Sequence[str]) -> str:
    return "; ".join(values) or "not observed"


def _matrix_value(value: object) -> str:
    if isinstance(value, str):
        text = value or "not observed"
    else:
        text = _joined(tuple(value))  # type: ignore[arg-type]
    return text.replace("|", "\\|").replace("\n", " ")


def _pattern_lines(patterns: Sequence[object]) -> list[str]:
    lines = []
    for pattern in patterns:
        source_ids = getattr(pattern, "source_ids")
        lines.append(
            "- **{}** — {}".format(
                getattr(pattern, "principle"),
                " ".join("[ref:{}]".format(item) for item in source_ids),
            )
        )
    if not lines:
        lines.append("- No pattern met the evidence threshold.")
    return lines


def _all_citations(registry: ReferenceRegistry) -> str:
    return " ".join("[ref:{}]".format(item) for item in registry.source_ids)


def _atomic_write(path: Path, text: str) -> None:
    _reject_symlink_components(path)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=".{}-".format(path.name), suffix=".tmp", dir=str(path.parent)
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        _reject_symlink_components(path)
        os.replace(temporary_path, path)
    except Exception:
        try:
            temporary_path.unlink()
        except FileNotFoundError:
            pass
        raise


def _reject_symlink_components(path: Path) -> None:
    current = path.absolute()
    while True:
        if current.is_symlink():
            raise ReferenceValidationError(
                "Reference registry and document paths cannot contain symlinks"
            )
        if current == current.parent:
            return
        current = current.parent
