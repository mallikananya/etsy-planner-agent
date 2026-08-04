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

## Phase 4: Commercial packaging and campaigns

Planned only after the template platform is accepted:

- package customer deliverables from canonical assets;
- generate listing visuals exclusively from canonical rasters;
- allow SEO and market systems to describe, never redefine, accepted identity;
- require claim evidence and human approval before marketplace actions.

## Phase 5: Etsy integration

Planned only after packaging and campaign review:

- prepare draft payloads from approved manifests;
- validate prices, files, images, claims, and credentials;
- require an explicit approval gate for network writes;
- keep final listing publication manual.

## Engineering rules

- validate external input at boundaries;
- keep immutable canonical contracts;
- fail fast on rendering, evidence, quality, or licensing errors;
- keep generated outputs and secrets out of Git;
- use test-first changes and conventional commits;
- preserve at least 80% coverage for every implementation phase.
