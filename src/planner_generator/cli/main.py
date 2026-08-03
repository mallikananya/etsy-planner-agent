from __future__ import annotations

import argparse
import sys
from pathlib import Path

from planner_generator.assets.registry import (
    load_asset_registry,
    validate_asset_registry,
)
from planner_generator.product_compiler import compile_product
from planner_generator.product_specification.loader import load_product_specification
from planner_generator.product_specification.models import SpecPurpose
from planner_generator.reference_corpus import (
    load_reference_corpus,
    validate_reference_corpus,
)
from planner_generator.reference_corpus.analysis.patterns import synthesize_patterns
from planner_generator.reference_corpus.ingestion import ReferenceIngestionService
from planner_generator.reference_corpus.ingestion.retrieval import PinnedHttpsRetriever
from planner_generator.reference_corpus.ingestion.snapshots import SnapshotRetriever
from planner_generator.reference_corpus.registry import (
    ReferenceRegistry,
    validate_generated_reference_documents,
    write_reference_documents,
    write_reference_registry,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="planner-generator",
        description="Validate canonical truth and build Phase 2 reference/asset intelligence.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser(
        "validate-product-spec",
        help="Validate a canonical ProductSpecification without writing artifacts.",
    )
    validate_parser.add_argument("--spec", required=True, help="ProductSpecification JSON path.")

    render_parser = subparsers.add_parser(
        "render-foundation-fixture",
        help="Render only the two-page Phase 1 smoke fixture through the canonical compiler.",
    )
    render_parser.add_argument("--spec", required=True, help="Foundation ProductSpecification JSON path.")
    render_parser.add_argument("--output", required=True, help="Output root for the isolated revision/run.")
    render_parser.add_argument("--run-id", default=None, help="Optional deterministic run identifier.")

    reference_validate = subparsers.add_parser(
        "validate-reference-corpus",
        help="Validate a data-driven reference source registry without retrieving it.",
    )
    reference_validate.add_argument("--sources", required=True)

    reference_build = subparsers.add_parser(
        "build-reference-intelligence",
        help="Ingest references and generate the structured registry and corpus documents.",
    )
    reference_build.add_argument("--sources", required=True)
    reference_build.add_argument("--snapshot-map")
    reference_build.add_argument("--snapshot-root")
    reference_build.add_argument(
        "--live",
        action="store_true",
        help="Retrieve configured public HTTPS pages using the pinned safe retriever.",
    )
    reference_build.add_argument("--retrieved-on", required=True)
    reference_build.add_argument("--output", required=True)
    reference_build.add_argument(
        "--registry-output",
        help="Optional exact registry JSON destination (defaults under --output).",
    )
    reference_build.add_argument(
        "--docs-output",
        help="Optional exact generated-docs directory (defaults under --output).",
    )

    asset_validate = subparsers.add_parser(
        "validate-asset-registry",
        help="Validate the closed, reject-by-default Phase 2 asset registry.",
    )
    asset_validate.add_argument("--registry", required=True)
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)

    if args.command == "validate-reference-corpus":
        corpus = load_reference_corpus(Path(args.sources))
        validate_reference_corpus(corpus)
        print("Reference corpus valid: {} sources.".format(len(corpus.sources)))
        return

    if args.command == "validate-asset-registry":
        registry = load_asset_registry(Path(args.registry))
        validate_asset_registry(registry)
        print("Asset registry valid: {} registered assets.".format(len(registry.records)))
        return

    if args.command == "build-reference-intelligence":
        _build_reference_intelligence(args)
        return

    specification = load_product_specification(args.spec)

    if args.command == "validate-product-spec":
        print(
            f"Product specification valid: {specification.identity.product_id} "
            f"revision {specification.revision} ({specification.declared_page_count} pages)."
        )
        return

    if specification.purpose is not SpecPurpose.FOUNDATION_FIXTURE:
        raise SystemExit(
            "render-foundation-fixture accepts only purpose=foundation_fixture; commercial generation is disabled in Phase 1."
        )
    result = compile_product(specification, Path(args.output), run_id=args.run_id)
    print("Foundation fixture rendered through the canonical product compiler.")
    print(f"Artifact manifest: {result.manifest_path}")
    print(f"Quality report: {result.quality_report_path}")
    print(f"Minimal contact sheet: {result.contact_sheet_path}")


def _build_reference_intelligence(args: argparse.Namespace) -> None:
    corpus = load_reference_corpus(Path(args.sources))
    validate_reference_corpus(corpus)
    has_snapshots = bool(args.snapshot_map or args.snapshot_root)
    if args.live == has_snapshots:
        raise ValueError(
            "Choose exactly one retrieval mode: --live or both --snapshot-map and --snapshot-root."
        )
    if has_snapshots:
        if not args.snapshot_map or not args.snapshot_root:
            raise ValueError("Snapshot retrieval requires both map and root paths.")
        retriever = SnapshotRetriever(
            corpus, Path(args.snapshot_map), Path(args.snapshot_root)
        )
    else:
        retriever = PinnedHttpsRetriever()
    registry = ReferenceRegistry.ingest_corpus(
        corpus,
        ReferenceIngestionService(retriever),
        retrieved_on=args.retrieved_on,
    )
    output = Path(args.output)
    registry_destination = (
        Path(args.registry_output)
        if args.registry_output
        else output / "reference-registry.json"
    )
    docs_destination = (
        Path(args.docs_output) if args.docs_output else output / "docs"
    )
    registry_path = write_reference_registry(
        registry, registry_destination
    )
    docs = write_reference_documents(
        registry,
        synthesize_patterns(registry.records),
        docs_destination,
        generated_on=args.retrieved_on,
    )
    validate_generated_reference_documents(registry, docs_destination)
    print("Reference intelligence built from {} configured sources.".format(len(registry.records)))
    print("Reference registry: {}".format(registry_path))
    print("Generated corpus documents: {}".format(len(docs)))


if __name__ == "__main__":
    main(sys.argv[1:])
