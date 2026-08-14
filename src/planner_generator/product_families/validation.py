from __future__ import annotations

from planner_generator.product_families.models import ProductFamily
from planner_generator.product_families.registry import ProductFamilyRegistry


def validate_product_family(family: ProductFamily) -> None:
    if not isinstance(family, ProductFamily):
        raise TypeError("family must be a ProductFamily.")
    ProductFamily.from_dict(family.to_dict())
    if not family.supported_format_ids:
        raise ValueError("Product family must declare at least one supported format.")


def validate_product_family_registry(registry: ProductFamilyRegistry) -> None:
    if not isinstance(registry, ProductFamilyRegistry):
        raise TypeError("registry must be a ProductFamilyRegistry.")
    if not registry.families:
        raise ValueError("Product family registry must not be empty.")
    for family in registry.families:
        validate_product_family(family)


__all__ = ("validate_product_family", "validate_product_family_registry")
