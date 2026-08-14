# Legacy Architecture Removal Report

Phase 7 removed the paths that could produce or publish product truth outside the canonical workflow.

| Removed path | Canonical replacement |
|---|---|
| `product_generation/` and `product_generator/` | `ProductSpecification` plus the sole `product_compiler.compile_product` entrypoint |
| `bundle_builder/` and `exports/bundle_exporter.py` | explicit product/revision/run artifacts and Phase 6 scheduling |
| `preview_mockup_renderer/` and surrogate preview writer | exact canonical PDF-page rasters; resolver retained at `artifacts/previews.py` |
| `listing_assets/`, `etsy_listing_asset_generator/`, `copywriting_engine/` | Phase 5 `campaign/`, `mockups/`, `copy/`, and `visual_quality/` |
| `review.py` and `review_showroom/` global discovery | explicit Phase 5 review artifacts plus `review/etsy_draft_review.py` |
| `etsy_publisher/` and arbitrary-payload `etsy_integration/submission.py` | `release/` plus `publishing/etsy/` |
| static taxonomy candidates | hash-bound `EtsyCapabilitySnapshot` data |
| mutable workflow completion flags | canonical run state and append-only orchestration/operation histories |

Useful low-level Etsy behavior was reimplemented under the canonical boundary: PKCE OAuth, runtime config, read-only shop discovery, current taxonomy/property mappings, HTTP transport, image/file multipart upload, remote read-back, and activation. No deleted legacy command remains in the public CLI.

Temporary `planner_specs` and `theme_engine` data structures remain only behind the Phase 1 legacy adapter and low-level canonical renderer. They are forbidden dependencies for Phase 3, campaign, orchestration, release, and Etsy publishing domains and cannot expose a product-generation command.
