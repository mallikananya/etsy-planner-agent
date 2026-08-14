# Etsy Planner Agent

This repository now includes the **approval-gated Etsy release foundation**. The active system combines Phase 1 canonical product truth, Phase 2 reference/asset intelligence, Phase 3 deterministic design resolution, Phase 5 fixture-safe marketing, Phase 6 bounded multi-job scheduling, and Phase 7 immutable release validation plus resumable Etsy draft operations.

Phase 4's verified customer-product compiler is not present yet. Phase 6 therefore still ends fixture jobs at a genuine release escalation. Phase 7 is verified with a synthetic, explicitly addressed release fixture and a closed mock Etsy client. No real Etsy draft or live listing is created by repository verification.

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

Validate the lightweight Phase 5 input and build a local listing package:

```bash
planner-generator validate-marketing-input \
  --manifest tests/fixtures/marketing_studio/verified-product-manifest.json

output_dir="$(mktemp -d)"
planner-generator build-listing-package \
  --manifest tests/fixtures/marketing_studio/verified-product-manifest.json \
  --output "$output_dir" \
  --run-id phase5-smoke
```

The build creates demonstrations, traceable mockups, an ordered carousel, exactly 13 tags, listing copy, pricing/category recommendations, claim/copy/visual/license/Etsy QA reports, contact sheets, gallery and mobile simulations, and a local showroom. Every slide claim is bound to the exact canonical page shown in its proof. The final listing-package manifest is written last and only after a deterministic PASS. No network or publication code is reachable from this entrypoint.

Validate and run the representative Phase 6 opportunity batch:

```bash
planner-generator validate-orchestration-config \
  --policy specs/orchestration/daily_policy.json \
  --opportunities tests/fixtures/orchestration/opportunities.json

output_dir="$(mktemp -d)"
planner-generator run-orchestration-batch \
  --policy specs/orchestration/daily_policy.json \
  --opportunities tests/fixtures/orchestration/opportunities.json \
  --output "$output_dir" \
  --batch-id phase6-smoke
```

The configured queue evaluates three opportunities, rejects the unsafe unlicensed/reference-conflicted candidate before generation, and runs two isolated fixture jobs concurrently. Each selected job records immutable transitions, exact artifact hashes, explicit retry state, a compact review package, and operational metrics. Both smoke jobs end in `NEEDS_OPERATOR_REVIEW` with `missing_phase4_verified_product`; this is the correct release-gate outcome until Phase 4 exists.

Operator feedback creates a new immutable revision history. Run that exact history without directory discovery:

```bash
planner-generator run-orchestration-revision \
  --policy specs/orchestration/daily_policy.json \
  --opportunities tests/fixtures/orchestration/opportunities.json \
  --history <revision-job-history.json> \
  --parent-history <revision-requested-parent-history.json> \
  --output <same-output-root>
```

Validate or simulate an exact Phase 7 release candidate:

```bash
planner-generator validate-release-candidate \
  --release <release-candidate.json> \
  --artifact-root <exact-artifact-root> \
  --output <preflight-report.json>

planner-generator simulate-etsy-release \
  --release <release-candidate.json> \
  --artifact-root <exact-artifact-root> \
  --output "$(mktemp -d)"
```

Simulation writes an append-only operation journal, a hash-bound draft receipt, and a compact internal draft-review page. It performs no network request and cannot publish. Real operations are isolated under `planner-generator etsy`: `create-draft` requires `--confirm-create-draft`, while `publish` separately requires `--confirm-live`, the exact draft receipt, a current approval record, the exact artifact root, and a current data-driven Etsy capability snapshot. See [the Phase 7 release guide](docs/PHASE7_RELEASE.md).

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
- `demonstrations/` adds sample-content overlays only to sections already present in an exact verified page.
- `mockups/` composes local deterministic scenes from exact verified pages or declared demonstrations.
- `campaign/` is the sole public Phase 5 entrypoint and owns verified input loading, storyboards, carousel rendering, reports, and package publication.
- `copy/` derives identity-preserving copy, 13 tags, compatibility text, and policy-based pricing only from verified product truth.
- `visual_quality/` evaluates claim/proof provenance, message bounds, thumbnail safety, text-ledger agreement, and composition duplication.
- `revision/` owns bounded deterministic retry, escalation, and block behavior.
- `opportunities/` owns explainable integer scoring, hard admission gates, and deterministic daily selection.
- `orchestration/` owns isolated job paths, immutable lifecycle transitions, dependency-aware retry, bounded concurrency, resume, and the fixture-safe stage runner.
- `final_review/` owns Phase 6 compact release-review packages and hash-locked approve, reject, and request-revision decisions. Approval reopens every required artifact through its exact run root and verifies the recorded SHA-256.
- `observability/` derives bounded operational metrics from immutable job projections without storing private copy or credentials.
- `release/` owns the closed `ReleaseCandidate`, exact-byte preflight, approval decisions, and receipt contracts.
- `publishing/etsy/` owns current capability snapshots, runtime-only credentials, append-only operation journals, resumable draft submission, remote comparison, and explicit publication.
- `review/` owns the compact internal Etsy draft review and exports the canonical approve/reject/request-revision contracts.
- `workflow/` resolves one product context used by rendering and artifact publication.

Reference media is evidence only and can never be promoted to a product asset. External assets require verified source and license evidence, zero paid cost, compatible commercial/redistribution rights, technical approval, and an explicit usage scope. AI and code-generated assets use hash-bound provenance and may only supply visual layers; required text remains deterministic. AI output without captured provider-license evidence is rejected, and AI output with that evidence still requires originality and protected-brand review.

Market and SEO modules may suggest opportunities, but they cannot change accepted product identity. Compiler and renderer modules do not import market, SEO, listing, campaign, or Etsy packages.

The old bundle generator, hard-coded product generator, fixed listing carousel/copy pipelines, arbitrary-payload Etsy submission, global showroom discovery, and mutable completion-flag workflow have been removed. `planner_specs` and `theme_engine` remain temporary inputs only for the Phase 1 adapter and low-level renderer; Phase 3 and the marketplace release path cannot import them.

## Test and verify

```bash
python -m pytest
python -m pytest --cov --cov-report=term-missing
ruff check src tests
```

Phase details live in [docs/PRD.md](docs/PRD.md), [docs/WORKFLOW.md](docs/WORKFLOW.md), and [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md). Reference provenance and quality expectations live under [docs/references](docs/references).
