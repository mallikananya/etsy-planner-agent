# Phase 7 Etsy Release Operations

Phase 7 has one marketplace path:

```text
ReleaseCandidate
  -> exact local preflight
  -> create/resume Etsy draft
  -> ordered image and customer-file uploads
  -> remote comparison
  -> compact final review
  -> approve, reject, or request revision
  -> separate explicit publication
```

The publisher never accepts a loose Etsy payload and never searches output folders. Product facts, files, image order, claims/QA/license identifiers, and final-approval policy come from the immutable release. Credentials exist only in runtime environment variables; OAuth state and token files are atomically written with owner-only permissions beneath the ignored `.etsy/` directory.

Local verification uses `validate-release-candidate` and `simulate-etsy-release`. The simulator is a closed in-memory draft service and has no working publish method. A mocked end-to-end test separately proves approval and explicit activation without contacting Etsy.

Real `etsy create-draft` requires `--confirm-create-draft`, a current capability snapshot, matching runtime shop identity, and exact artifacts. `etsy publish` requires `--confirm-live`, the same release and artifacts, a `MATCH` draft receipt, and a current hash-bound approval. Do not place runtime journals, draft receipts, token files, private capability snapshots, or publication receipts in Git.

The release adapter follows Etsy Open API v3's draft lifecycle: `createDraftListing`, listing-image upload, digital-file upload, listing-property updates, read-back verification, then `updateListing(state=active)` only in the explicit publication command. Digital customer files are limited to five files and 20 MB each. Capability snapshots must be regenerated when shop taxonomy or property IDs change.

Operational limitation: this repository does not yet contain the Phase 4 producer for genuine customer artifacts. Automated verification therefore uses a synthetic release fixture. A real draft should be attempted only after Phase 4 supplies a production release candidate and the operator separately authorizes that exact run.
