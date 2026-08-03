# Etsy Planner Agent

This repository has completed the **Reference and Asset Intelligence** implementation phase. The active system now combines the Phase 1 canonical product foundation with a data-driven reference corpus and a reject-by-default registry for zero-paid or generated visual assets.

Phase 2 still does **not** generate a commercial product, listing campaign, customer bundle, or Etsy draft. Earlier commercial commands remain disabled while Phase 3 is built on these evidence and provenance contracts.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
python -m pip install -e ".[dev]"
```

Secrets belong in `.env` only. Never commit `.env` or generated customer assets.

## Public commands

Validate the canonical fixture:

```bash
planner-generator validate-product-spec \
  --spec tests/fixtures/product_specs/minimal_multiformat.json
```

Render the two-page, two-format smoke fixture to a temporary location:

```bash
output_dir="$(mktemp -d)"
planner-generator render-foundation-fixture \
  --spec tests/fixtures/product_specs/minimal_multiformat.json \
  --output "$output_dir"
```

The render creates isolated paths of the form:

```text
<output>/<product-id>/revisions/<revision>/runs/<run-id>/
  canonical/pdf/<format>/product.pdf
  canonical/previews/<format>/page-0001.png
  review/minimal-contact-sheet.png
  manifests/artifact-manifest.json
  manifests/quality-report.json
  workflow/state.json
```

Previews are exact rasters of canonical PDF pages. Their manifest records bind the source PDF hash and one-based page number. Ambiguous asset licensing, contradictory page counts, unsupported claims, and render failures are hard failures.

Validate the data-driven reference source file without retrieving anything:

```bash
planner-generator validate-reference-corpus \
  --sources specs/references/sources.yaml
```

Build reference intelligence either from confined offline snapshots or through the pinned public-HTTPS retriever:

```bash
planner-generator build-reference-intelligence \
  --sources tests/reference_corpus/fixtures/phase2_sources.yaml \
  --snapshot-map tests/reference_corpus/fixtures/snapshot_map.json \
  --snapshot-root tests/reference_corpus/fixtures \
  --retrieved-on 2026-08-03 \
  --output "$(mktemp -d)"

planner-generator validate-asset-registry \
  --registry specs/assets/registry.json
```

The first command writes a hash-bound `reference-registry.json` and generates all four corpus documents. Reference HTML and image bytes are discarded after analysis; only bounded retrieval metadata and SHA-256 image evidence remain. Live retrieval uses direct, DNS-pinned HTTPS with SSRF, redirect, media-type, response-size, and image-count limits.

## Canonical architecture

- `product_specification/` owns accepted identity, inventory, formats, capabilities, and revision.
- `artifacts/` owns deterministic run paths, SHA-256 records, and manifests.
- `product_compiler/` exposes the sole public `compile_product` entrypoint.
- `quality/` owns deterministic policy outcomes and hash-bound claim evidence.
- `reference_corpus/` retrieves and analyzes data-driven links while separating product observations from campaign observations.
- `assets/` owns acquisition, generated provenance, license evidence, usage scopes, immutable registry records, and pre-render policy gates.
- `workflow/` resolves one product context used by rendering and artifact publication.

Reference media is evidence only and can never be promoted to a product asset. External assets require verified source and license evidence, zero paid cost, compatible commercial/redistribution rights, technical approval, and an explicit usage scope. AI and code-generated assets use hash-bound provenance and may only supply visual layers; required text remains deterministic. AI output without captured provider-license evidence is rejected, and AI output with that evidence still requires originality and protected-brand review.

Market and SEO modules may suggest opportunities, but they cannot change accepted product identity. Compiler and renderer modules do not import market, SEO, listing, campaign, or Etsy packages.

## Test and verify

```bash
python -m pytest
python -m pytest --cov --cov-report=term-missing
ruff check src tests
```

Phase details live in [docs/PRD.md](docs/PRD.md), [docs/WORKFLOW.md](docs/WORKFLOW.md), and [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md). Reference provenance and quality expectations live under [docs/references](docs/references).
