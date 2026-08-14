"""Canonical, versioned product contracts for deterministic generation.

Public integration API:

* Build or load immutable contracts with :class:`ProductSpecification`.
* Use :func:`identity_sha256` for product identity and
  :func:`canonical_sha256` for a complete specification revision.
* Convert legacy in-memory bundle/theme/page objects with
  :func:`adapt_legacy_bundle_theme`; the adapter performs no I/O and requires an
  explicitly accepted :class:`ProductIdentity`.
"""

from planner_generator.product_specification.canonical import (
    canonical_json,
    canonical_json_bytes,
    canonical_sha256,
    identity_sha256,
    sha256_bytes,
    sha256_file,
)
from planner_generator.product_specification.claims import (
    SUPPORTED_CAPABILITIES,
    SUPPORTED_CLAIM_IDS,
)
from planner_generator.product_specification.legacy_adapter import (
    adapt_legacy_bundle,
    adapt_legacy_bundle_theme,
)
from planner_generator.product_specification.loader import (
    load_product_specification,
    product_specification_from_json,
)
from planner_generator.product_specification.models import (
    CURRENT_SCHEMA_VERSION,
    AssetInput,
    CanonicalPage,
    CanonicalSection,
    DesignIntent,
    InventoryEntry,
    NavigationLink,
    OutputFormat,
    ProductIdentity,
    ProductSpecification,
    SpecPurpose,
)

__all__ = [
    "CURRENT_SCHEMA_VERSION",
    "SUPPORTED_CAPABILITIES",
    "SUPPORTED_CLAIM_IDS",
    "AssetInput",
    "CanonicalPage",
    "CanonicalSection",
    "DesignIntent",
    "InventoryEntry",
    "NavigationLink",
    "OutputFormat",
    "ProductIdentity",
    "ProductSpecification",
    "SpecPurpose",
    "adapt_legacy_bundle_theme",
    "adapt_legacy_bundle",
    "canonical_json",
    "canonical_json_bytes",
    "canonical_sha256",
    "identity_sha256",
    "load_product_specification",
    "product_specification_from_json",
    "sha256_bytes",
    "sha256_file",
]
