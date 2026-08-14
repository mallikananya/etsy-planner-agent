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

## Phase 3: Product-Family and Creative-Template Platform

Phase 3 replaces the universal worksheet assumption with six independent, composable concerns:

1. structural product-family behavior;
2. niche-specific buyer and content requirements;
3. Atelier Aurelia parent quality policy and collection art direction;
4. declarative page-family compositions;
5. semantic-preserving format adaptation;
6. downstream mockup/campaign compatibility metadata.

The implemented representative pairs are:

- `dated_navigable_planner` + `student_planning` + `academic_editorial.v1`;
- `guided_workbook` + `small_business_branding` + `modern_business.v1`;
- `tracker_and_log` + `home_management` + `warm_home_management.v1`.

Twenty-four production templates cover every required role across all four Phase 3 formats. Experimental, validated, and deprecated examples prove maturity gates; only production templates are eligible for autonomous selection. The versioned ranking policy uses integer basis points and stable candidate-ID tie breaks. Hard compatibility, reference, asset, content, format, and maturity gates run before ranking.

Each resolved plan binds the exact product specification and identity hashes, registry hashes, reference-corpus digest, design profile, templates, adapters, semantic page fingerprints, asset/license hashes, scoring policy, and candidate score. Candidate-local visual failures fall back to the next compatible composition. Missing roles, identity drift, unlicensed or changed assets, stale reference evidence, and renderer infrastructure errors stop the run.

Phase 3 outputs are deliberately lightweight: representative SVG samples, an exact-byte sample manifest, a contact sheet, the resolved design plan, and the selection report. No full commercial bundle is produced.

## Phase 5: Marketing Studio and Automated Visual QA

Phase 5 is implemented as a strict downstream consumer of a `VerifiedProductManifest`. Because the Phase 4 verified customer-product compiler is not yet in this repository, the checked-in smoke manifest is explicitly marked `verified_product_fixture`. It contains two lightweight SVG pages and cannot be mistaken for a commercial customer product.

The marketing pipeline:

- rejects any upstream decision other than `PASS`;
- verifies every source file, SHA-256, relative path, SVG resource, claim, capability, revision, and page binding before rendering;
- creates demonstrations only by overlaying sample content onto declared page sections;
- composes mockups only from exact verified pages or declared demonstrations;
- requires each slide's visible mockup to contain the exact artifact referenced by its claim evidence;
- preserves the canonical product name while generating natural copy, exactly 13 unique tags, compatibility language, and a local policy-based price recommendation;
- admits external campaign assets only through exact-byte `marketing_only` license approval and propagates attribution;
- runs deterministic provenance, claim, message, thumbnail, text-ledger, composition, copy, and Etsy checks;
- retries presentation-local failures within a fixed budget, blocks unsafe evidence/license failures, and escalates persistent uncertainty;
- writes the final listing-package manifest only after the selected attempt passes;
- performs no Etsy API call, payload creation, draft creation, or publication.

## Phase 6: Autonomous Orchestration and Final Review

Phase 6 coordinates multiple independent product opportunities through one bounded local scheduler. Opportunity inputs and scheduler limits are data-driven. Scores use integer basis points with a complete component report; hard eligibility failures cannot be offset by a high weighted score.

Every selected opportunity owns an explicit product/revision/run coordinate and immutable attempt directories. Stage runners return exact artifact IDs, relative paths, hashes, QA decisions, and scores. The scheduler never searches for a newest folder, a first manifest, a global mockup, or another product's output. Failed attempts remain available while only dependent active artifacts are invalidated.

Known presentation and generation failures can revise within configured per-stage and per-product budgets. External failures record deterministic backoff and can remain in `RETRY_WAITING` for safe resume. Legal ambiguity, false required claims, corrupt customer files, secret exposure, and other hard failures cannot be retried into success.

Only a production runner with all required release and QA artifacts may reach `READY_FOR_FINAL_REVIEW`. Approval reopens every required artifact from the explicit run root and verifies its active binding, stage, and SHA-256. Operator feedback creates a new immutable revision that must be run through its exact history path. The current repository has no Phase 4 verified customer-product producer, so the checked-in Phase 6 runner accepts only `verified_product_fixture` inputs and creates `fixture_escalation` review cards. Those cards may be rejected or sent to a new immutable revision, but never approved as Etsy-ready.

## Phase 7: Etsy Release, Final Approval, and Legacy Removal

Phase 7 accepts only one explicit immutable `ReleaseCandidate`. It verifies every uploadable byte before creating or changing a draft, constructs listing facts only from the release, uses current data-driven taxonomy and attribute capabilities, and records every remote operation in an append-only journal. Successful operations are resumed rather than repeated; uncertain write outcomes block for reconciliation.

Remote verification compares draft state, title, description, tags, category, attributes, price, quantity, digital type, image order, and customer file names. Only `MATCH` can be approved. Approval is tied to the exact release, receipt, listing, and remote-state hashes. Live publication is a separate explicit command; it revalidates local files and re-fetches the remote draft, so any post-approval change invalidates approval.

The automated Phase 7 flow is mocked. The repository does not contain a Phase 4 production artifact producer, and no real Etsy draft is created without a separately authorized operational command.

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
11. Structural families cannot contain niche aesthetics, and design profiles cannot change identity or semantic content.
12. Every required role must have a production template for every requested format before autonomous selection.
13. Format adapters preserve the same semantic-page fingerprint; low-ink removes decoration only.
14. Reference-pattern IDs must resolve through a structured index bound to the exact corpus digest.
15. Candidate selection and fallback are deterministic and fully reported.
16. Phase 5 mockups and slides must retain the exact canonical page hash through every derivation.
17. Visible proof must be the artifact named by the selected claim evidence, not merely another valid page.
18. Final listing copy cannot change product identity or include internal development language.
19. The final marketing manifest is never published after render failure, `BLOCK`, or `ESCALATE`.
20. Opportunity hard gates take precedence over weighted commercial scores.
21. Every job transition and active artifact is bound to explicit product, revision, run, attempt, and content hashes.
22. Revision invalidates only the responsible stage and its dependents; failed attempt files remain immutable.
23. Retry budgets and named subsystem concurrency limits come from versioned configuration.
24. Fixture, incomplete, or stale review packages cannot be approved.
25. No Phase 6 command creates an Etsy request, draft, or live listing.
26. Phase 7 draft creation consumes no arbitrary payload or discovered output folder.
27. Partial uploads resume from exact successful operations without recreating the listing.
28. Authentication, invalid payload, modified artifact, and uncertain-write failures cannot be retried into success.
29. Remote draft changes invalidate final approval.
30. Live publication requires separate explicit confirmation and cannot be reached by a scheduled batch.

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
- three structural families, three niche profiles, three differentiated design profiles, and four format adapters;
- declarative page-template manifests, compatibility, maturity, deterministic ranking, and visual-QA fallback;
- exact Phase 2 asset authorization and reference-pattern binding before candidate construction;
- lightweight representative sample rendering and machine-validated selection reports.
- fixture-safe demonstrations, mockups, campaign planning, listing copy, visual QA, bounded revision, and local showroom generation;
- versioned verified-product, slide-brief, visual-report, and listing-package schemas.
- explainable opportunity queues, bounded multi-job scheduling, immutable histories, selective retries, compact review packages, and local operational metrics;
- fixture-safe multi-job verification that ends in explicit Phase 4 escalations.
- immutable release validation, mocked Etsy draft submission, resumable operation journals, remote comparison, and approval-gated explicit publication code;
- migrated OAuth/shop/taxonomy/constraint foundations with credentials kept out of manifests and receipts;
- legacy generation, global-discovery, fixed-campaign, and arbitrary-payload publishing removal.

Out of scope:

- a full commercial product or customer bundle;
- surrogate or campaign preview generation;
- Phase 4 customer ZIPs and full commercial products;
- SEO-driven product mutation;
- production release-candidate completion until Phase 4 supplies verified customer files and receipts;
- a real Etsy draft or publication during automated verification;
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
