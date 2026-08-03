# Canonical Foundation Workflow

Only the foundation workflow is public in Phase 1. Legacy commercial generation, campaign preview, bundle export, and Etsy draft commands are intentionally disabled.

## 1. Validate the product specification

```bash
planner-generator validate-product-spec \
  --spec tests/fixtures/product_specs/minimal_multiformat.json
```

Validation resolves identity, revision, formats, inventory, capabilities, navigation, theme, and licenses before any renderer is invoked. Contradictory page counts, unsupported claims, and ambiguous asset licenses fail here.

## 2. Render the foundation fixture

```bash
planner-generator render-foundation-fixture \
  --spec tests/fixtures/product_specs/minimal_multiformat.json \
  --output <temporary-directory>
```

The command calls the sole public product compiler. The compiler creates one deterministic run context and routes rendering through `CanonicalRenderCoordinator`:

```text
validated ProductSpecification
  -> resolved product context
  -> canonical PDFs for every format
  -> exact per-page PDF rasters
  -> minimal contact sheet
  -> hash-bound artifact manifest
  -> deterministic quality report and workflow state
```

Any render or raster failure stops the job before the artifact manifest is published.

## 3. Inspect the run

For each format, inspect `canonical/pdf/<format>/product.pdf` and its exact rasters under `canonical/previews/<format>/`. Inspect `review/minimal-contact-sheet.png` for both pages and both formats.

In `manifests/artifact-manifest.json`, confirm each preview provenance record contains:

- the exact canonical PDF asset identifier;
- the same SHA-256 stored on that PDF record;
- the source page number;
- the `exact_pdf_page_raster` derivation.

Review `manifests/quality-report.json` and `workflow-state.json`. Run roots are isolated under `<product>/revisions/<revision>/runs/<run>`.

## Temporary legacy adaptation

`product_specification.legacy_adapter` can translate useful bundle and theme files into an in-memory canonical specification. The adapter preserves the accepted bundle name; market and SEO metadata remain advisory. Adaptation does not reactivate legacy generation commands.

## Reference maintenance

Add or edit source records in `specs/references/sources.yaml`. No code change is required. The loader validates the file against the reference-corpus contract. See `docs/references/` for the corpus, matrix, commercial-pattern notes, and Atelier Aurelia quality standard.

## Prohibited Phase 1 outputs

Do not create a customer bundle, ZIP package, listing campaign, marketplace payload, Etsy draft, or full commercial planner during this phase.
