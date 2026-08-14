# Canonical Foundation and Intelligence Workflow

Foundation, intelligence, bounded design-sample, fixture-safe marketing, multi-job orchestration, and approval-gated Etsy release workflows are public. The obsolete commercial generators and arbitrary-payload publisher have been removed.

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

## Phase 3 design-platform validation

```bash
planner-generator validate-design-platform
```

This command loads the family, content-profile, design-profile, template, format-adapter, asset, reference-registry, and stable reference-pattern configurations. It verifies:

- family/niche resolution and every required page role;
- at least one production template for each required role and all declared formats;
- design-profile and template compatibility;
- exact registered asset bytes approved for `product_embedded` use;
- stable reference-pattern IDs bound to the exact Phase 2 reference-registry digest;
- parent-brand, template-maturity, and closed-schema contracts.

New product families, niches, profiles, templates, adapters, approved assets, and reference patterns are added through configuration and registries, not selector code.

## Resolve and render bounded samples

```bash
planner-generator render-design-samples \
  --spec tests/fixtures/product_specs/phase3_academic_sample.json \
  --output <temporary-directory>
```

The resolver follows this deterministic flow:

```text
ProductSpecification + DesignIntent
  -> resolve structural family and niche requirements
  -> verify reference-pattern evidence and approved exact asset bytes
  -> hard-filter template/profile/format/maturity combinations
  -> rank compatible combinations with template-ranking.v1 integer basis points
  -> render cover, defining, dense, simple, A4 print, tablet, and low-ink samples
  -> evaluate template failure conditions and bounded content density
  -> evaluate product, asset, and visual hard policies
  -> fall back after candidate-local failure or select the highest passing plan
  -> write hash-bound plan, selection report, sample manifest, and contact sheet
```

The run is isolated at `<output>/<product>/revisions/<revision>/runs/<run>/`. Renderer infrastructure failures stop immediately. Experimental and validated templates may support internal prototypes when autonomy is disabled, but only production templates can reach an autonomous run.

The legacy `planner_specs`, `theme_engine`, `brand_system`, stacked page layout, and hard-coded product design paths remain compatibility-only for earlier fixtures. They are not imported by Phase 3 domains and are not authoritative for resolved designs.

## Prohibited Phase 3 outputs

Do not create a customer bundle, ZIP package, listing campaign, marketplace payload, Etsy draft, or full commercial planner during this phase.

## Phase 5 marketing input

Phase 5 begins only at a closed `VerifiedProductManifest` boundary:

```bash
planner-generator validate-marketing-input \
  --manifest tests/fixtures/marketing_studio/verified-product-manifest.json
```

Validation reads every page from the manifest directory with symlink confinement and a byte limit, verifies the exact SHA-256, rejects unsafe SVG elements or external resources, checks the visible-text ledger, and verifies every claim against product revision, specification hash, capability, artifact hash, and page number. A non-PASS upstream decision stops here.

The checked-in input is deliberately `verified_product_fixture`, not a commercial product. Phase 4 must eventually produce the same contract with actual customer artifacts before a production listing package can be claimed.

## Build and inspect the local listing package

```bash
planner-generator build-listing-package \
  --manifest tests/fixtures/marketing_studio/verified-product-manifest.json \
  --output <temporary-directory> \
  --run-id phase5-smoke
```

```text
verified manifest + exact page bytes + claim ledger
  -> section-safe filled demonstrations
  -> canonical-page mockups
  -> product-specific SlideBrief sequence
  -> identity-preserving listing copy and exactly 13 tags
  -> claim, copy, visual, asset-license, and Etsy QA
  -> bounded presentation revision
  -> carousel and local review surfaces
  -> listing-package manifest written last after PASS
```

Inspect `marketing/review/mockup-contact-sheet.svg`, `carousel-contact-sheet.svg`, `etsy-gallery-simulation.svg`, `mobile-thumbnail-simulation.svg`, and `showroom.html`. The five machine-readable reports live under `marketing/reports/`. Confirm `publication_performed` is `false` in the final manifest.

When `marketing_asset_ids` are declared, both `--asset-registry` and `--asset-root` are required. Each exact file must be approved for `marketing_only`; attribution notices flow into the asset-license report. Reference media and product-only assets are never accepted as campaign decoration.

## Prohibited Phase 5 outputs

Do not create a customer PDF, customer ZIP, Etsy request payload, draft, or live listing. Phase 5 prepares a local package for review only.

## Phase 6 opportunity and scheduler validation

```bash
planner-generator validate-orchestration-config \
  --policy specs/orchestration/daily_policy.json \
  --opportunities tests/fixtures/orchestration/opportunities.json
```

The policy owns daily job limits, maximum concurrency, stage and total retry budgets, minimum opportunity/release scores, deterministic external backoff, and named AI/browser/Etsy/reference concurrency limits. Opportunity reports expose every score component and every hard rejection reason.

## Run and inspect a bounded batch

```bash
planner-generator run-orchestration-batch \
  --policy specs/orchestration/daily_policy.json \
  --opportunities tests/fixtures/orchestration/opportunities.json \
  --output <temporary-directory> \
  --batch-id phase6-smoke
```

The representative queue contains two eligible, visually distinct fixture products and one unsafe opportunity rejected before generation. The selected jobs run concurrently in:

```text
runs/<product_id>/revision-<number>/<run_id>/
  attempts/attempt-<number>/<stage>/
  history/job-history.json
  review/release-review-package.json
```

Inspect `batches/<batch_id>/batch-manifest.json`, `queue/queue-snapshot.json`, `review/final-review-inbox.json`, and `observability/metrics.json`. Each active artifact is resolved only by its explicit ID, stage, relative path, and SHA-256. Failed attempt files are retained for diagnosis.

The fixture runner executes the real Phase 5 campaign pipeline, then records `NEEDS_OPERATOR_REVIEW` because Phase 4 customer files do not exist. Resume a persisted external wait with the same command plus `--resume`.

## Record a final-review decision

```bash
planner-generator record-final-review-decision \
  --history <job-history.json> \
  --package <release-review-package.json> \
  --decision request-revision \
  --reason "Supply a Phase 4 verified customer product" \
  --output <same-output-root> \
  --timestamp <UTC-ISO-8601>
```

Approve is accepted only for a current, hash-matching `production_release_candidate`. Reject and request-revision are available for genuine fixture escalations; request-revision creates a new immutable revision job.

Run only that explicitly returned revision history; no newest-folder discovery is permitted:

```bash
planner-generator run-orchestration-revision \
  --policy specs/orchestration/daily_policy.json \
  --opportunities tests/fixtures/orchestration/opportunities.json \
  --history <revision-job-history.json> \
  --parent-history <revision-requested-parent-history.json> \
  --output <same-output-root>
```

Approval additionally verifies that the hero, contact sheets, release artifact, and all required QA reports are active bindings in the same job and that every exact file still matches its recorded SHA-256.

## Prohibited Phase 6 outputs

Do not treat a fixture escalation as a release candidate. Do not generate or commit customer bundles, runtime job databases, temporary batch outputs, Etsy payloads, drafts, credentials, or live listings.

## Phase 7 release and Etsy draft workflow

Phase 7 consumes only a closed, `release_status=verified` `ReleaseCandidate`. It never searches an output folder. Validate all exact bytes first:

```bash
planner-generator validate-release-candidate \
  --release <release-candidate.json> \
  --artifact-root <exact-artifact-root> \
  --output <etsy-preflight-report.json>
```

Preflight checks manifest closure, 13 unique tags, contiguous upload order, a hero-first carousel, hashes, sizes, PNG dimensions, PDF signatures, ZIP integrity, ZIP traversal, and hidden/cache/token files. Etsy's current limit of five digital files at 20 MB each is a hard local gate; taxonomy and attribute IDs come from a hash-bound capability snapshot rather than Python constants.

Use the local verification path for development and CI:

```bash
planner-generator simulate-etsy-release \
  --release <release-candidate.json> \
  --artifact-root <exact-artifact-root> \
  --output <temporary-directory>
```

The simulator exercises create, ordered image upload, ordered file upload, remote comparison, the operation journal, and the draft receipt. It performs no network request and cannot publish.

Real draft creation is distinct and explicit:

```bash
planner-generator etsy create-draft \
  --release <release-candidate.json> \
  --artifact-root <exact-artifact-root> \
  --capabilities <current-etsy-capability-snapshot.json> \
  --output <private-runtime-directory> \
  --confirm-create-draft
```

Credentials are read at execution time from `ETSY_API_KEY`, `ETSY_API_SECRET`, `ETSY_ACCESS_TOKEN`, and `ETSY_SHOP_ID`. The journal writes an `IN_PROGRESS` marker before each remote action, persists the listing ID immediately after confirmed creation, and skips only exact successful operations. HTTP 429 responses use bounded backoff. Connection loss or a server failure after a write is uncertain and blocks for reconciliation instead of repeating the write.

Record one local decision with `etsy approve`, `etsy reject`, or `etsy request-revision`. Approval binds the release hash, draft receipt hash, Etsy listing ID, and exact verified remote-state hash. Publication is separate:

```bash
planner-generator etsy publish \
  --release <release-candidate.json> \
  --artifact-root <exact-artifact-root> \
  --draft-receipt <etsy-draft-receipt.json> \
  --approval <etsy-draft-approval.json> \
  --capabilities <same-current-capability-snapshot.json> \
  --output <publication-receipt.json> \
  --confirm-live
```

Before activation, the command revalidates local artifacts, fetches the draft again, rejects remote changes, confirms the listing is still a draft, and checks the exact approval. Scheduled and batch paths do not call live publication.
