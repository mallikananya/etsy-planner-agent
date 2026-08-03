# Etsy Planner Agent

This repository is in the **Canonical Truth and Pipeline Foundation** phase. The active system validates one immutable, versioned product specification and renders a deliberately small foundation fixture through one public compiler and one canonical render coordinator.

Phase 1 does **not** generate a commercial product, listing campaign, customer bundle, or Etsy draft. Earlier public generation commands are disabled while later phases are rebuilt on the canonical contracts.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
python -m pip install -e ".[dev]"
```

Secrets belong in `.env` only. Never commit `.env` or generated customer assets.

## Foundation commands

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

## Canonical architecture

- `product_specification/` owns accepted identity, inventory, formats, capabilities, and revision.
- `artifacts/` owns deterministic run paths, SHA-256 records, and manifests.
- `product_compiler/` exposes the sole public `compile_product` entrypoint.
- `quality/` owns deterministic policy outcomes and hash-bound claim evidence.
- `reference_corpus/` loads data-driven reference links from `specs/references/sources.yaml`.
- `workflow/` resolves one product context used by rendering and artifact publication.

Market and SEO modules may suggest opportunities, but they cannot change accepted product identity. Compiler and renderer modules do not import market, SEO, listing, campaign, or Etsy packages.

## Test and verify

```bash
python -m pytest
python -m pytest --cov --cov-report=term-missing
ruff check src tests
```

Phase details live in [docs/PRD.md](docs/PRD.md), [docs/WORKFLOW.md](docs/WORKFLOW.md), and [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md). Reference provenance and quality expectations live under [docs/references](docs/references).
