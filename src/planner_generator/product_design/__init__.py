"""Public Phase 3 design-resolution surface."""

from .models import (
    CompatibilityReport,
    ProductDesignResolution,
    ResolvedDesignPlan,
    SelectionReport,
)
from .selection import resolve_product_design

__all__ = (
    "CompatibilityReport",
    "ProductDesignResolution",
    "ResolvedDesignPlan",
    "SelectionReport",
    "resolve_product_design",
)
