# Atelier Aurelia Quality Standard

Version 1.0 defines the Phase 1 release gate for deterministic planner products. Every result is immutable, identifies one registered policy, and carries a normalized score only as diagnostic context. Scores never cancel failures.

## Decision precedence

1. `BLOCK` when any failed policy has `HARD` severity.
2. `ESCALATE` when a remaining failed policy requires human review.
3. `REVISE` when any other policy fails.
4. `PASS` only when every policy passes.

The registry rejects duplicate policy IDs and evaluates in sorted ID order. A report re-derives its decision from results, rejects duplicate results, and binds the outcome to the exact product-spec and artifact-manifest SHA-256 digests.

## Required quality dimensions

- **Artifact integrity:** output exists, opens, matches the manifest, and has a recomputed content digest.
- **Content completeness:** the bundle contains the promised pages, variants, paper sizes, instructions, and license files.
- **Visual and print safety:** typography is legible; content stays inside defined safe areas; lines remain usable; fonts, page boxes, color handling, and output intent match the declared profile. PDF 2.0 and PDF/X-4 are treated as precise standards claims [ref:iso-32000-2-pdf2] [ref:iso-15930-7-pdfx4].
- **Navigation and accessibility:** bookmarks, internal links, reading order, headings, language, and tags are checked when claimed [ref:w3c-wcag22-pdf-techniques] [ref:pdf-association-pdfua].
- **Listing truthfulness:** the title, description, previews, manifest, and customer files agree; marketplace and IP statements remain accurate [ref:etsy-creativity-standards] [ref:etsy-seller-policy] [ref:etsy-intellectual-property-policy].
- **Contract validity:** serialized reports and reference data conform to the declared JSON Schema 2020-12 dialect [ref:json-schema-2020-12-core] [ref:json-schema-2020-12-validation].

## Evidence freshness

`ClaimEvidence` supports one named capability for one product revision and spec digest, using one artifact ID and exact artifact SHA-256. A changed spec, regenerated artifact, different product revision, unrelated artifact ID, or different capability invalidates the binding. Page references improve traceability but do not weaken digest verification.

Human review remains mandatory for judgment-heavy checks configured by policy. A human may resolve the underlying issue or approve a new revision; review cannot rewrite a hard failure into a pass without new, passing evidence.
