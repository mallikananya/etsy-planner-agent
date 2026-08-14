"""Deterministic upload ordering from immutable release records."""

from __future__ import annotations

from typing import Tuple

from planner_generator.release.models import CustomerFile, ListingImage, ReleaseCandidate


def ordered_listing_images(candidate: ReleaseCandidate) -> Tuple[ListingImage, ...]:
    return tuple(sorted(candidate.listing_images, key=lambda item: item.upload_order))


def ordered_customer_files(candidate: ReleaseCandidate) -> Tuple[CustomerFile, ...]:
    return tuple(sorted(candidate.customer_files, key=lambda item: item.upload_order))
