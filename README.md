# Etsy Planner Agent

This repository has completed the **Product-Family and Creative-Template Platform** implementation phase. The active system combines Phase 1 canonical product truth, Phase 2 reference/asset intelligence, and Phase 3 deterministic family, niche, design-profile, template, format-adapter, and candidate-selection contracts.

Phase 3 still does **not** generate a full commercial product, listing campaign, customer bundle, or Etsy draft. It resolves a complete design plan and renders only bounded representative SVG samples. Earlier commercial commands remain disabled until the template platform is accepted for downstream generation.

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

Validate the complete Phase 3 registry graph, including exact asset bytes and reference-pattern evidence:

```bash
planner-generator validate-design-platform
```

Resolve the checked-in academic sample and render only its representative candidate pages:

```bash
output_dir="$(mktemp -d)"
planner-generator render-design-samples \
  --spec tests/fixtures/product_specs/phase3_academic_sample.json \
  --output "$output_dir"
```

The sample run writes a hash-bound resolved plan, explainable selection report, seven SVG samples (including distinct A4, tablet, and low-ink adaptations), their exact-byte manifest, and a minimal SVG contact sheet under the product/revision/run path. Template failure conditions and bounded-density checks can reject a candidate and trigger deterministic fallback. It writes no PDFs, ZIPs, campaign images, listing copy, marketplace payloads, or Etsy drafts.

## Canonical architecture

- `product_specification/` owns accepted identity, inventory, formats, capabilities, and revision.
- `artifacts/` owns deterministic run paths, SHA-256 records, and manifests.
- `product_compiler/` exposes the sole public `compile_product` entrypoint.
- `quality/` owns deterministic policy outcomes and hash-bound claim evidence.
- `reference_corpus/` retrieves and analyzes data-driven links while separating product observations from campaign observations.
- `assets/` owns acquisition, generated provenance, license evidence, usage scopes, immutable registry records, and pre-render policy gates.
- `product_families/` owns behavior, required roles, navigation expectations, format support, and variant rules without niche aesthetics.
- `content_profiles/` owns buyer jobs, vocabulary, required roles, objections, prohibited claims, and evidence-pattern IDs.
- `creative_system/` owns the Atelier Aurelia parent policy plus collection-level typography, palettes, grids, and approved motif references.
- `templates/` owns declarative page compositions, compatibility, maturity, and versioned integer-basis-point ranking.
- `format_adapters/` owns semantic-preserving Letter, A4, tablet 4:3, and low-ink adaptations.
- `product_design/` is the sole cross-domain Phase 3 resolver, fallback selector, report writer, and bounded sample-rendering surface.
- `workflow/` resolves one product context used by rendering and artifact publication.

Reference media is evidence only and can never be promoted to a product asset. External assets require verified source and license evidence, zero paid cost, compatible commercial/redistribution rights, technical approval, and an explicit usage scope. AI and code-generated assets use hash-bound provenance and may only supply visual layers; required text remains deterministic. AI output without captured provider-license evidence is rejected, and AI output with that evidence still requires originality and protected-brand review.

Market and SEO modules may suggest opportunities, but they cannot change accepted product identity. Compiler and renderer modules do not import market, SEO, listing, campaign, or Etsy packages.

The legacy `planner_specs`, `theme_engine`, palette-oriented `brand_system`, universal stacked layout, and hard-coded product design modules are compatibility inputs only. Phase 3 code cannot import them. A `DesignProfile`, not the legacy `theme` mapping, is authoritative for Phase 3 sample composition; pure geometry helpers remain reusable.

## Test and verify

```bash
python -m pytest
python -m pytest --cov --cov-report=term-missing
ruff check src tests
```

Phase details live in [docs/PRD.md](docs/PRD.md), [docs/WORKFLOW.md](docs/WORKFLOW.md), and [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md). Reference provenance and quality expectations live under [docs/references](docs/references).
