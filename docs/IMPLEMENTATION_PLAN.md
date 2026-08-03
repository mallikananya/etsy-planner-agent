# Implementation Plan

## Phase 1: Canonical Truth and Pipeline Foundation

Status: implemented on `codex/canonical-product-foundation`, pending final verification and merge.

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

## Phase 2: Canonical product composition

Planned only after Phase 1 approval:

- expand page composition behind `ProductSpecification`;
- add reusable, specification-driven page components;
- introduce larger fixtures without hardcoded product inventory;
- preserve canonical artifact, evidence, and quality contracts.

## Phase 3: Commercial packaging and campaigns

Planned only after canonical product composition is accepted:

- package customer deliverables from canonical assets;
- generate listing visuals exclusively from canonical rasters;
- allow SEO and market systems to describe, never redefine, the accepted product;
- require claim evidence and human approval before marketplace actions.

## Phase 4: Etsy integration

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
