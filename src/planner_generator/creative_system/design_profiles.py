"""Immutable collection design profiles and deterministic registry loading."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Tuple

from .brand_policy import BrandPolicy
from .grids import GridDefinition
from .palettes import ColorPalette
from .typography import TypographySystem
from .validation import (
    load_bounded_json,
    require_closed_fields,
    require_identifier,
    string_tuple,
)


DESIGN_PROFILE_SCHEMA_VERSION = "1.0"
MAX_PROFILE_FILES = 100


@dataclass(frozen=True)
class BuyerFit:
    niches: Tuple[str, ...]
    emotional_attributes: Tuple[str, ...]

    def __post_init__(self) -> None:
        niches = string_tuple(self.niches, "buyer_fit niches")
        if any(require_identifier(item, "niche") != item for item in niches):
            raise AssertionError("identifier validation must return its input")
        object.__setattr__(self, "niches", tuple(sorted(niches)))
        emotional_attributes = string_tuple(
            self.emotional_attributes, "emotional_attributes"
        )
        for attribute in emotional_attributes:
            require_identifier(attribute, "emotional attribute")
        object.__setattr__(
            self, "emotional_attributes", tuple(sorted(emotional_attributes))
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "BuyerFit":
        require_closed_fields(data, ("niches", "emotional_attributes"), "buyer_fit")
        return cls(tuple(data["niches"]), tuple(data["emotional_attributes"]))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "niches": list(self.niches),
            "emotional_attributes": list(self.emotional_attributes),
        }


@dataclass(frozen=True)
class CompositionProfile:
    grid: GridDefinition
    density_range: Tuple[float, float]
    corner_style: str
    divider_style: str
    ornament_frequency: str

    def __post_init__(self) -> None:
        if not isinstance(self.grid, GridDefinition):
            raise TypeError("composition grid must be a GridDefinition.")
        density = tuple(_density(value) for value in self.density_range)
        if len(density) != 2 or density[0] > density[1]:
            raise ValueError("density_range must contain an ascending minimum and maximum.")
        object.__setattr__(self, "density_range", density)
        for field_name in ("corner_style", "divider_style", "ornament_frequency"):
            require_identifier(getattr(self, field_name), field_name)

    @property
    def grid_id(self) -> str:
        return self.grid.grid_id

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CompositionProfile":
        fields = (
            "grid",
            "density_range",
            "corner_style",
            "divider_style",
            "ornament_frequency",
        )
        require_closed_fields(data, fields, "composition")
        return cls(
            grid=GridDefinition.from_dict(data["grid"]),
            density_range=tuple(data["density_range"]),
            corner_style=data["corner_style"],
            divider_style=data["divider_style"],
            ornament_frequency=data["ornament_frequency"],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "grid": self.grid.to_dict(),
            "density_range": list(self.density_range),
            "corner_style": self.corner_style,
            "divider_style": self.divider_style,
            "ornament_frequency": self.ornament_frequency,
        }


@dataclass(frozen=True)
class ProfileAssets:
    allowed_asset_sets: Tuple[str, ...]
    prohibited_asset_categories: Tuple[str, ...]

    def __post_init__(self) -> None:
        allowed = string_tuple(
            self.allowed_asset_sets, "allowed_asset_sets", allow_empty=True
        )
        for asset_id in allowed:
            require_identifier(asset_id, "allowed asset set")
            if not asset_id.startswith("asset."):
                raise ValueError("Allowed asset sets must use declarative asset IDs.")
        object.__setattr__(self, "allowed_asset_sets", tuple(sorted(allowed)))
        prohibited = string_tuple(
            self.prohibited_asset_categories,
            "prohibited_asset_categories",
            allow_empty=True,
        )
        for category in prohibited:
            require_identifier(category, "prohibited asset category")
        object.__setattr__(
            self, "prohibited_asset_categories", tuple(sorted(prohibited))
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProfileAssets":
        fields = ("allowed_asset_sets", "prohibited_asset_categories")
        require_closed_fields(data, fields, "profile assets")
        return cls(tuple(data[fields[0]]), tuple(data[fields[1]]))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "allowed_asset_sets": list(self.allowed_asset_sets),
            "prohibited_asset_categories": list(self.prohibited_asset_categories),
        }


@dataclass(frozen=True)
class DesignProfile:
    schema_version: str
    design_profile_id: str
    parent_brand_policy_id: str
    buyer_fit: BuyerFit
    typography: TypographySystem
    palette: ColorPalette
    composition: CompositionProfile
    assets: ProfileAssets
    compatible_template_families: Tuple[str, ...]
    compatible_campaign_families: Tuple[str, ...]

    def __post_init__(self) -> None:
        if self.schema_version != DESIGN_PROFILE_SCHEMA_VERSION:
            raise ValueError("Unsupported design profile schema_version.")
        require_identifier(self.design_profile_id, "design_profile_id")
        require_identifier(self.parent_brand_policy_id, "parent_brand_policy_id")
        for field_name, field_type in (
            ("buyer_fit", BuyerFit),
            ("typography", TypographySystem),
            ("palette", ColorPalette),
            ("composition", CompositionProfile),
            ("assets", ProfileAssets),
        ):
            if not isinstance(getattr(self, field_name), field_type):
                raise TypeError("{} has the wrong contract type.".format(field_name))
        object.__setattr__(
            self,
            "compatible_template_families",
            _identifier_tuple(
                self.compatible_template_families,
                "compatible_template_families",
            ),
        )
        object.__setattr__(
            self,
            "compatible_campaign_families",
            _identifier_tuple(
                self.compatible_campaign_families,
                "compatible_campaign_families",
            ),
        )

    @property
    def referenced_asset_ids(self) -> Tuple[str, ...]:
        return self.assets.allowed_asset_sets

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DesignProfile":
        fields = (
            "schema_version",
            "design_profile_id",
            "parent_brand_policy_id",
            "buyer_fit",
            "typography",
            "palette",
            "composition",
            "assets",
            "compatible_template_families",
            "compatible_campaign_families",
        )
        require_closed_fields(data, fields, "design profile")
        return cls(
            schema_version=data["schema_version"],
            design_profile_id=data["design_profile_id"],
            parent_brand_policy_id=data["parent_brand_policy_id"],
            buyer_fit=BuyerFit.from_dict(data["buyer_fit"]),
            typography=TypographySystem.from_dict(data["typography"]),
            palette=ColorPalette.from_dict(data["palette"]),
            composition=CompositionProfile.from_dict(data["composition"]),
            assets=ProfileAssets.from_dict(data["assets"]),
            compatible_template_families=tuple(
                data["compatible_template_families"]
            ),
            compatible_campaign_families=tuple(
                data["compatible_campaign_families"]
            ),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "design_profile_id": self.design_profile_id,
            "parent_brand_policy_id": self.parent_brand_policy_id,
            "buyer_fit": self.buyer_fit.to_dict(),
            "typography": self.typography.to_dict(),
            "palette": self.palette.to_dict(),
            "composition": self.composition.to_dict(),
            "assets": self.assets.to_dict(),
            "compatible_template_families": list(
                self.compatible_template_families
            ),
            "compatible_campaign_families": list(
                self.compatible_campaign_families
            ),
        }


@dataclass(frozen=True)
class DesignProfileRegistry:
    profiles: Tuple[DesignProfile, ...]

    def __post_init__(self) -> None:
        profiles = tuple(self.profiles)
        if not profiles:
            raise ValueError("Design profile registry cannot be empty.")
        if any(not isinstance(profile, DesignProfile) for profile in profiles):
            raise TypeError("Registry profiles must be DesignProfile values.")
        identifiers = [profile.design_profile_id for profile in profiles]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Design profile IDs must be unique.")
        object.__setattr__(
            self,
            "profiles",
            tuple(sorted(profiles, key=lambda profile: profile.design_profile_id)),
        )

    @property
    def profile_ids(self) -> Tuple[str, ...]:
        return tuple(profile.design_profile_id for profile in self.profiles)

    def get(self, profile_id: str) -> Optional[DesignProfile]:
        return next(
            (
                profile
                for profile in self.profiles
                if profile.design_profile_id == profile_id
            ),
            None,
        )

    def require(self, profile_id: str) -> DesignProfile:
        profile = self.get(profile_id)
        if profile is None:
            raise KeyError("Unknown design profile '{}'.".format(profile_id))
        return profile

    def validate_brand_policy(self, policy: BrandPolicy) -> None:
        if not isinstance(policy, BrandPolicy):
            raise TypeError("policy must be a BrandPolicy.")
        mismatched = tuple(
            profile.design_profile_id
            for profile in self.profiles
            if profile.parent_brand_policy_id != policy.policy_id
        )
        if mismatched:
            raise ValueError(
                "Design profiles reference an unknown parent brand policy: {}.".format(
                    ", ".join(mismatched)
                )
            )


def load_design_profile(path: str | Path) -> DesignProfile:
    return DesignProfile.from_dict(load_bounded_json(path))


def load_design_profile_registry(path: str | Path) -> DesignProfileRegistry:
    directory = Path(path)
    if directory.is_symlink():
        raise ValueError("Design profile registry path cannot be a symlink.")
    if not directory.is_dir():
        raise NotADirectoryError(directory)
    paths = tuple(sorted(directory.glob("*.v1.json"), key=lambda item: item.name))
    if not paths:
        raise ValueError("Design profile registry cannot be empty.")
    if len(paths) > MAX_PROFILE_FILES:
        raise ValueError("Design profile registry exceeds the file limit.")
    policy_paths = tuple(
        sorted(directory.glob("*.brand-policy.json"), key=lambda item: item.name)
    )
    if len(policy_paths) != 1:
        raise ValueError(
            "Design profile registry requires exactly one parent brand policy."
        )
    registry = DesignProfileRegistry(tuple(load_design_profile(item) for item in paths))
    registry.validate_brand_policy(BrandPolicy.load(policy_paths[0]))
    return registry


def _density(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("density_range values must be numbers.")
    normalized = float(value)
    if not 0 <= normalized <= 1:
        raise ValueError("density_range values must be between zero and one.")
    return normalized


def _identifier_tuple(values: Tuple[str, ...], field_name: str) -> Tuple[str, ...]:
    normalized = string_tuple(values, field_name)
    for value in normalized:
        require_identifier(value, field_name)
    return tuple(sorted(normalized))
