# Implementation Plan

## Phase 1: Canonical Truth and Pipeline Foundation

Status: implemented as the prerequisite canonical foundation.

Sequence:

1. Define an immutable, versioned `ProductSpecification` and strict validation.
2. Add deterministic product/revision/run paths, SHA-256 artifact records, and manifests.
3. Adapt useful legacy bundle and theme inputs without accepting market-derived identity.
4. Enforce compiler and renderer dependency boundaries.
5. Expose one public `compile_product` entrypoint and one canonical render coordinator.
6. Disable surrogate previews and public legacy generation commands.
7. Add deterministic quality, claim-evidence, revision-decision, and license policies.
8. Add a data-driven reference-source schema and corpus documentation.
9. Verify a two-page, two-format fixture with one internal navigation link.

Exit checks:

- one public product compiler;
- one canonical render coordinator;
- no active hardcoded Soft Life inventory;
- no compiler/renderer dependency on SEO, market, listing, campaign, or Etsy packages;
- exact canonical preview provenance;
- hash-bound claims and reject-by-default asset licensing;
- deterministic quality decisions;
- all tests passing with at least 80% coverage on new and changed modules;
- no commercial product or Etsy draft generated.

## Phase 2: Reference and Asset Intelligence

Status: implemented and verified on `codex/reference-asset-intelligence`.

- ingest multiple configured public references through platform-specific or generic adapters;
- retain bounded source/retrieval evidence while discarding source media bytes;
- keep product facts separate from campaign observations;
- synthesize shared and niche principles into four generated corpus documents;
- create immutable asset, license, AI/code provenance, usage-scope, and policy contracts;
- reject ambiguous, incompatible, paid, copied, branded, or technically invalid assets;
- gate declared compiler assets before output paths or render side effects;
- expose only validation and intelligence commands, with deterministic offline fixtures.

## Phase 3: Product-family and template platform

Status: implemented and verified on `codex/product-family-template-platform`.

- added immutable structural-family and niche-content registries with three representative families;
- added the Atelier Aurelia parent quality policy and three visibly distinct collection design profiles;
- added 27 declarative template manifests, including 24 production templates with complete required-role and four-format coverage;
- added Letter, A4, tablet 4:3, and low-ink adapters that preserve semantic fingerprints;
- added exact code-generated, zero-paid motif assets with Phase 2 license and hash provenance;
- added a stable reference-pattern index bound to the generated Phase 2 reference-registry digest;
- added hard compatibility/maturity/asset/content gates, versioned integer ranking, deterministic candidate enumeration, and visual-QA fallback;
- added hash-bound resolved plans with persisted per-format adaptations, selection reports, representative SVG samples, exact-byte sample manifests, and contact sheets;
- enforced canonical navigation evidence, template failure-condition QA, symlink-safe artifact and asset paths, bounded selected assets, and attribution propagation;
- retained one public product compiler and one canonical full-render coordinator while keeping Phase 3 resolution upstream;
- kept all full commercial generation, packaging, campaign, listing, and Etsy entrypoints disabled.

Phase 3 verification uses `validate-design-platform` and `render-design-samples` with `phase3_academic_sample.json`. It produces no full product.

## Phase 4: Verified customer-product compilation

Status: not implemented in this branch.

- compile complete customer products from accepted Phase 3 design plans;
- package canonical customer deliverables and exact page rasters;
- emit a PASS-bound production `VerifiedProductManifest` using the Phase 5 consumer schema;
- retain product/revision/run, template, format, page, claim, artifact, and license bindings.

## Phase 5: Marketing Studio and automated visual QA

Status: fixture-safe implementation complete; production verification awaits Phase 4 artifacts.

- added immutable verified-product, page, claim, buyer, demonstration, mockup, slide, listing, QA, and revision contracts;
- added exact-byte, symlink-confined input loading and safe local SVG validation;
- added section-safe demonstration rendering and canonical-page mockup composition;
- added relevant deterministic campaign planning with exact claim-to-visible-proof binding;
- added identity-preserving copy, exactly 13 tags, compatibility language, category/attributes, and policy-based pricing;
- added hard license approval for optional `marketing_only` assets with attribution propagation;
- added deterministic visual/copy/claim/Etsy QA and bounded PASS/REVISE/ESCALATE/BLOCK revision behavior;
- added carousel, mockup/contact sheets, gallery/mobile simulations, and a consolidated local showroom;
- added a final-manifest-last rule so render or QA failures cannot produce a verified package;
- kept all product generation, customer ZIPs, Etsy payloads, drafts, and live publication out of scope.

## Phase 6: Autonomous orchestration and final review

Status: local-first orchestration foundation implemented; production release completion awaits Phase 4.

- added closed opportunity candidates, explainable integer scoring, hard eligibility gates, and deterministic daily limits;
- added per-product/revision/run/attempt isolation with no global, latest, or fallback artifact discovery;
- added immutable job projections and append-only transition histories with exact input/output hashes;
- added dependency-aware invalidation so known failures restart only their responsible stage and dependents;
- added hard-block, operator-escalation, repairable, and retryable-external failure classes;
- added deterministic backoff receipts, per-stage and total retry budgets, bounded job concurrency, and named subsystem concurrency limits;
- added persisted `RETRY_WAITING` resume behavior and retained failed attempt directories;
- added compact final-review inboxes, production-readiness gates, and hash-locked approve/reject/request-revision decisions with exact active-artifact verification;
- added an explicit revision-history runner so operator revisions execute without latest-folder discovery;
- added operational metrics for selection, state, retries, templates, assets, and estimated generation cost;
- added a representative two-job fixture batch plus one policy-rejected unsafe opportunity;
- fixture jobs must escalate at release with `missing_phase4_verified_product` and cannot be approved.

## Phase 7: Etsy integration and publication

Status: implementation and mocked end-to-end verification complete; a production operational run awaits Phase 4 artifacts and separate authorization.

- added a closed immutable `ReleaseCandidate` and schemas for candidates, capability snapshots, preflight, operation journals, remote comparison, approvals, and receipts;
- added exact-byte, size, image-dimension, PDF, ZIP-integrity, traversal, hidden-file, and token-file preflight;
- added data-driven live taxonomy and attribute mappings with no hard-coded category authority;
- migrated runtime-only OAuth, read-only shop discovery, transport, constraint handling, and Open API v3 calls;
- added deterministic idempotency coordinates, append-only operation histories, resumable uploads, bounded safe retry, and uncertain-write reconciliation blocks;
- added exact remote draft comparison, a compact internal review page, and immutable approve/reject/request-revision records;
- added a separate `--confirm-live` publication action that revalidates local bytes and invalidates approval after any remote draft change;
- removed both old product generators, hard-coded inventory, bundle exporter, surrogate previews, fixed carousel/copy paths, global showroom discovery, mutable completion flags, and arbitrary-payload publishing;
- added local validate/simulate commands plus explicit nested Etsy operational commands;
- verified the full flow with mocked Etsy transport only; no real Etsy draft or publication is part of automated verification.

## Engineering rules

- validate external input at boundaries;
- keep immutable canonical contracts;
- fail fast on rendering, evidence, quality, or licensing errors;
- keep generated outputs and secrets out of Git;
- use test-first changes and conventional commits;
- preserve at least 80% coverage for every implementation phase.
