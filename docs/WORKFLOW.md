# Canonical Foundation and Intelligence Workflow

Only foundation and intelligence workflows are public through Phase 2. Legacy commercial generation, campaign preview, bundle export, and Etsy draft commands remain intentionally disabled.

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

Add or edit source records in `specs/references/sources.yaml`; no Python change is required. Validate them with:

```bash
planner-generator validate-reference-corpus --sources specs/references/sources.yaml
```

For a live public-HTTPS build, use `build-reference-intelligence --live`. For deterministic CI and smoke verification, provide both `--snapshot-map` and `--snapshot-root`. The build writes a digest-bound structured registry and regenerates all four files under `docs/references/`. Do not edit those generated documents by hand; freshness validation rejects disconnected changes.

The retriever pins a prevalidated public IP to the original TLS hostname, ignores ambient proxy/cookie/credential state, bounds redirects and bytes, accepts only HTML plus safe raster image types, and stores only hashes and metadata. An inaccessible source becomes an explicit review record and contributes no pattern.

## Asset registry workflow

```text
candidate bytes + source/license evidence
  -> immutable AssetRecord
  -> reject-by-default license and usage-scope policy
  -> technical raster validation and hash match
  -> atomic acquisition and immutable registry update
  -> compiler authorization before any render side effect
```

Validate the registry with:

```bash
planner-generator validate-asset-registry --registry specs/assets/registry.json
```

The permitted scopes are `customer_file_redistributed`, `product_embedded`, `marketing_only`, and `source_only`. A marketing-only asset is rejected from customer output. Required attribution propagates from the approved record. Reference media, copied seller content, protected branding, paid candidates, unclear rights, incompatible redistribution, or incomplete generated provenance are hard rejections or quarantine outcomes. AI generation starts rejected without provider-license evidence and remains `NEEDS_REVIEW` for originality and protected-brand checks after that evidence is supplied.

## Prohibited Phase 2 outputs

Do not create a customer bundle, ZIP package, listing campaign, marketplace payload, Etsy draft, or full commercial planner during this phase.
