# Reference Corpus

The reference corpus is the evidence base for Atelier Aurelia product contracts. It contains public standards and first-party marketplace policies, not copied product catalogs or competitor inventories. The machine-readable source of truth is `specs/references/sources.yaml`; application code does not contain a URL allowlist.

## Governance

- Use first-party standards, policy, or standards-association pages whenever possible.
- Give every source a stable `source_id`; IDs and URLs must each be unique.
- Store only public `http` or `https` URLs.
- Usage and license notes must describe relevance and reuse boundaries in original language without reproducing source text.
- Treat a source as design input, not as proof that a generated artifact satisfies a claim. Artifact claims require exact `ClaimEvidence` bindings and QA results.

The corpus currently covers WCAG-oriented PDF techniques [ref:w3c-wcag22-pdf-techniques], PDF/UA guidance [ref:pdf-association-pdfua], PDF and print-exchange standards [ref:iso-32000-2-pdf2] [ref:iso-15930-7-pdfx4], Etsy seller/IP rules [ref:etsy-seller-policy] [ref:etsy-creativity-standards] [ref:etsy-intellectual-property-policy], and JSON Schema 2020-12 [ref:json-schema-2020-12-core] [ref:json-schema-2020-12-validation].

## Adding or revising a source

Edit `sources.yaml`, preserving schema version `1.0` and the documented fields. No Python change is needed for a new URL. Run the focused reference-corpus tests; runtime validation rejects duplicate IDs, duplicate URLs, non-public URL schemes, empty fields, unsafe YAML extensions, empty required docs, and unknown IDs in the reference matrix.

Changing a URL or interpretation should be reviewed like a contract change. Existing generated evidence remains tied to its product revision and content digests; a corpus update does not silently make old evidence current.
