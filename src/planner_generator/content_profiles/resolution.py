from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

from planner_generator.content_profiles.models import ContentProfile
from planner_generator.product_families.models import ProductFamily


def _ordered_union(*collections: Tuple[str, ...]) -> Tuple[str, ...]:
    result = []
    for collection in collections:
        for item in collection:
            if item not in result:
                result.append(item)
    return tuple(result)


@dataclass(frozen=True)
class ResolvedContentRequirements:
    family_id: str
    niche_id: str
    required_page_roles: Tuple[str, ...]
    optional_page_roles: Tuple[str, ...]
    content_vocabulary: Tuple[str, ...]
    buyer_priorities: Tuple[str, ...]
    unsupported_claims: Tuple[str, ...]
    reference_patterns: Tuple[str, ...]


def resolve_content_profile(
    family: ProductFamily,
    profile: ContentProfile,
) -> ResolvedContentRequirements:
    if not isinstance(family, ProductFamily):
        raise TypeError("family must be a ProductFamily.")
    if not isinstance(profile, ContentProfile):
        raise TypeError("profile must be a ContentProfile.")
    if family.family_id not in profile.compatible_product_families:
        raise ValueError(
            "Content profile '{}' is not compatible with product family '{}'.".format(
                profile.niche_id, family.family_id
            )
        )
    supported = frozenset(family.supported_page_roles)
    unsupported_required = tuple(role for role in profile.required_page_roles if role not in supported)
    if unsupported_required:
        raise ValueError(
            "Product family '{}' does not support required niche page role(s): {}.".format(
                family.family_id, ", ".join(unsupported_required)
            )
        )
    unsupported_optional = tuple(role for role in profile.optional_page_roles if role not in supported)
    if unsupported_optional:
        raise ValueError(
            "Product family '{}' does not support optional niche page role(s): {}.".format(
                family.family_id, ", ".join(unsupported_optional)
            )
        )
    required = _ordered_union(family.required_page_roles, profile.required_page_roles)
    optional = tuple(
        role
        for role in _ordered_union(family.optional_page_roles, profile.optional_page_roles)
        if role not in required
    )
    return ResolvedContentRequirements(
        family_id=family.family_id,
        niche_id=profile.niche_id,
        required_page_roles=required,
        optional_page_roles=optional,
        content_vocabulary=profile.content_vocabulary,
        buyer_priorities=profile.buyer_priorities,
        unsupported_claims=profile.unsupported_claims,
        reference_patterns=profile.reference_patterns,
    )


__all__ = ("ResolvedContentRequirements", "resolve_content_profile")
