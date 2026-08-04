"""Parent-brand quality policy independent of collection aesthetics."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Mapping, Tuple

from .validation import (
    load_bounded_json,
    require_closed_fields,
    require_identifier,
    require_text,
    string_tuple,
)


BRAND_POLICY_SCHEMA_VERSION = "1.0"


@dataclass(frozen=True)
class BrandPolicy:
    schema_version: str
    policy_id: str
    brand_name: str
    max_customer_title_words: int
    required_principles: Tuple[str, ...]
    prohibited_behaviors: Tuple[str, ...]
    require_identity_match: bool
    require_approved_assets: bool
    require_traceable_mockups: bool
    require_thumbnail_hierarchy: bool
    require_emotional_promise: bool

    def __post_init__(self) -> None:
        if self.schema_version != BRAND_POLICY_SCHEMA_VERSION:
            raise ValueError("Unsupported brand policy schema_version.")
        require_identifier(self.policy_id, "policy_id")
        object.__setattr__(
            self, "brand_name", require_text(self.brand_name, "brand_name")
        )
        if (
            isinstance(self.max_customer_title_words, bool)
            or not isinstance(self.max_customer_title_words, int)
            or not 3 <= self.max_customer_title_words <= 30
        ):
            raise ValueError("max_customer_title_words must be between 3 and 30.")
        principles = string_tuple(self.required_principles, "required_principles")
        for principle in principles:
            require_identifier(principle, "required principle")
        object.__setattr__(self, "required_principles", principles)
        prohibited = string_tuple(
            self.prohibited_behaviors, "prohibited_behaviors"
        )
        for behavior in prohibited:
            require_identifier(behavior, "prohibited behavior")
        mandatory = {
            "keyword_stuffed_titles",
            "unsupported_claims",
            "unlicensed_assets",
            "random_palette_colors",
            "mixed_generic_clip_art",
        }
        if not mandatory.issubset(prohibited):
            raise ValueError(
                "prohibited_behaviors must include the Atelier Aurelia legal and quality minimums."
            )
        object.__setattr__(self, "prohibited_behaviors", prohibited)
        for field_name in (
            "require_identity_match",
            "require_approved_assets",
            "require_traceable_mockups",
            "require_thumbnail_hierarchy",
            "require_emotional_promise",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, bool):
                raise TypeError("{} must be a boolean.".format(field_name))
            if value is not True:
                raise ValueError(
                    "Atelier Aurelia safeguard '{}' must remain enabled.".format(
                        field_name
                    )
                )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "BrandPolicy":
        fields = (
            "schema_version",
            "policy_id",
            "brand_name",
            "max_customer_title_words",
            "required_principles",
            "prohibited_behaviors",
            "require_identity_match",
            "require_approved_assets",
            "require_traceable_mockups",
            "require_thumbnail_hierarchy",
            "require_emotional_promise",
        )
        require_closed_fields(data, fields, "brand policy")
        return cls(
            schema_version=data["schema_version"],
            policy_id=data["policy_id"],
            brand_name=data["brand_name"],
            max_customer_title_words=data["max_customer_title_words"],
            required_principles=tuple(data["required_principles"]),
            prohibited_behaviors=tuple(data["prohibited_behaviors"]),
            require_identity_match=data["require_identity_match"],
            require_approved_assets=data["require_approved_assets"],
            require_traceable_mockups=data["require_traceable_mockups"],
            require_thumbnail_hierarchy=data["require_thumbnail_hierarchy"],
            require_emotional_promise=data["require_emotional_promise"],
        )

    @classmethod
    def load(cls, path: str | Path) -> "BrandPolicy":
        return cls.from_dict(load_bounded_json(path))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "policy_id": self.policy_id,
            "brand_name": self.brand_name,
            "max_customer_title_words": self.max_customer_title_words,
            "required_principles": list(self.required_principles),
            "prohibited_behaviors": list(self.prohibited_behaviors),
            "require_identity_match": self.require_identity_match,
            "require_approved_assets": self.require_approved_assets,
            "require_traceable_mockups": self.require_traceable_mockups,
            "require_thumbnail_hierarchy": self.require_thumbnail_hierarchy,
            "require_emotional_promise": self.require_emotional_promise,
        }
