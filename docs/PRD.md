# Etsy Planner Agent PRD

## Product vision

Etsy Planner Agent will be a deterministic, local-first system for creating premium printable planner products. Before commercial generation resumes, the repository must establish one inspectable source of product truth and prevent market, SEO, campaign, or legacy code from silently redefining the product.

## Phase 1: Canonical Truth and Pipeline Foundation

Phase 1 accepts one immutable, versioned `ProductSpecification`. The resolved product context supplies:

- accepted product and brand identity;
- exact page inventory and declared page count;
- output formats and paper sizes;
- revision and run identity;
- deterministic artifact paths;
- supported capabilities and claims;
- theme, navigation, and asset-license decisions.

The phase has one public product compiler and one `CanonicalRenderCoordinator`. It renders only the two-page foundation fixture needed to prove PDF, preview, provenance, navigation, and manifest contracts.

## Phase 2: Reference and Asset Intelligence

Phase 2 adds two connected evidence systems without expanding into product generation:

- a reference corpus for Etsy listings, Etsy shops, Pinterest, public product pages, visual references, and evidence-only public documents;
- an asset registry for original code output, original AI output, public-domain, open-source, verified free-commercial-use, and user-provided assets.

Reference ingestion records requested/final URLs, date, access result, HTTP/media evidence, hashes, source modality, product architecture, page families, navigation, formats, breadth, product proof, campaign hierarchy, typography, density, coherence, hero/carousel/mockup logic, commercial proof, confidence, safe principles, and prohibited derivations. Product and campaign observations are immutable separate objects. Retrieved source media is hashed and discarded; it never becomes product artwork.

Asset evaluation is reject-by-default. Every approved record binds creator/source, license evidence, commercial/modification/redistribution facts, attribution obligations, Etsy compatibility, retrieval date, content hash, local ID/path, usage scopes, product usage, technical review, and provenance. AI assets additionally bind provider, model, prompt hash, generation date, output hash, and allowed use; they cannot provide required text. Missing provider-license evidence rejects an AI output, while complete evidence advances it only to originality and protected-brand review.

## Required behavior

1. Market research and SEO can return naming suggestions but cannot overwrite accepted identity.
2. Supplied page counts must equal the canonical page inventory.
3. Listing claims require supported capabilities and SHA-256-bound evidence.
4. Preview records must identify the exact source PDF hash and one-based page number.
5. PDF, raster, contact-sheet, and manifest failures stop the run.
6. Artifacts are isolated by product, revision, and run.
7. Hard-failure policies cannot be offset by weighted scores.
8. `PASS`, `REVISE`, `ESCALATE`, and `BLOCK` decisions are deterministic.
9. Reference sources are added as data, without Python changes.
10. Missing or ambiguous asset licenses block validation.

## Current boundaries

In scope:

- canonical schemas and Python contracts;
- temporary legacy bundle/theme adaptation;
- deterministic rendering, hashing, and manifests;
- exact canonical previews and a minimal contact sheet;
- quality, evidence, revision-decision, reference, and asset-license contracts;
- foundation and intelligence-only CLI commands and tests;
- pinned, bounded public-HTTPS reference retrieval;
- offline snapshot ingestion for deterministic tests;
- generated corpus documents and a pre-render asset approval gate.

Out of scope:

- a full commercial product;
- surrogate or campaign preview generation;
- customer ZIPs and listing campaigns;
- SEO-driven product mutation;
- Etsy draft creation, upload, or publication;
- a web application or SaaS platform.

## Later product direction

Later phases may restore customer bundles, listing assets, SEO, and marketplace workflows only as downstream consumers of accepted canonical artifacts. Human approval remains mandatory before marketplace publication.

## Non-functional requirements

- deterministic, local-first output;
- strict validation at system boundaries;
- no hardcoded secrets or ambiguous licenses;
- modular dependencies with no compiler/renderer imports from market or campaign packages;
- at least 80% coverage for new and changed modules;
- source, schemas, lightweight fixtures, and documentation restorable from GitHub.
