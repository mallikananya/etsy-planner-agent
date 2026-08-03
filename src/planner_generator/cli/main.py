from __future__ import annotations

import argparse
import sys
from pathlib import Path

from planner_generator.product_compiler import compile_product
from planner_generator.product_specification.loader import load_product_specification
from planner_generator.product_specification.models import SpecPurpose


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="planner-generator",
        description="Validate canonical product truth and render the Phase 1 foundation fixture.",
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
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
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


if __name__ == "__main__":
    main(sys.argv[1:])
