from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Mapping, Tuple


@dataclass(frozen=True)
class ListingCopy:
    product_name: str
    title: str
    description: str
    tags: Tuple[str, ...]
    feature_copy: Tuple[str, ...]
    included_files: Tuple[str, ...]
    compatibility_statements: Tuple[str, ...]
    download_instructions: Tuple[str, ...]
    digital_product_disclaimer: str
    personal_use_terms: str
    claim_ids: Tuple[str, ...]
    category: str
    attributes: Mapping[str, str]
    price_cents: int
    price_currency: str
    pricing_rationale: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "product_name": self.product_name,
            "title": self.title,
            "description": self.description,
            "tags": list(self.tags),
            "feature_copy": list(self.feature_copy),
            "included_files": list(self.included_files),
            "compatibility_statements": list(self.compatibility_statements),
            "download_instructions": list(self.download_instructions),
            "digital_product_disclaimer": self.digital_product_disclaimer,
            "personal_use_terms": self.personal_use_terms,
            "claim_ids": list(self.claim_ids),
            "category": self.category,
            "attributes": dict(self.attributes),
            "price_cents": self.price_cents,
            "price_currency": self.price_currency,
            "pricing_rationale": self.pricing_rationale,
        }
