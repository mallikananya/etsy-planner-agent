from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Mapping, Optional, Tuple

from planner_generator.product_specification.validation import (
    freeze_json,
    require_object_fields,
    require_unique,
    thaw_json,
    validate_capabilities,
    validate_claim_capability_support,
    validate_identifier,
    validate_license,
    validate_media_type,
    validate_relative_path,
    validate_requested_claim_ids,
)


CURRENT_SCHEMA_VERSION = "1.0.0"
MAX_ASSETS = 1000
MAX_FORMATS = 4
MAX_FOUNDATION_FORMATS = 2
MAX_INVENTORY_ENTRIES = 200
MAX_NAVIGATION_LINKS = 1000
MAX_PAGE_COUNT = 200
MAX_RENDERED_PAGE_RASTERS = 400
MAX_SECTIONS_PER_PAGE = 100


class SpecPurpose(str, Enum):
    FOUNDATION_FIXTURE = "foundation_fixture"
    PRODUCTION = "production"
    TEST = "test"


@dataclass(frozen=True)
class ProductIdentity:
    product_id: str
    product_name: str
    brand_name: str

    def __post_init__(self) -> None:
        validate_identifier(self.product_id, "product_id")
        if not isinstance(self.product_name, str) or not self.product_name.strip():
            raise ValueError("product_name must not be empty.")
        if not isinstance(self.brand_name, str) or not self.brand_name.strip():
            raise ValueError("brand_name must not be empty.")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProductIdentity":
        require_object_fields(
            data, ("product_id", "product_name", "brand_name"), label="product identity"
        )
        return cls(
            product_id=data["product_id"],
            product_name=data["product_name"],
            brand_name=data["brand_name"],
        )

    def to_dict(self) -> Dict[str, str]:
        return {
            "product_id": self.product_id,
            "product_name": self.product_name,
            "brand_name": self.brand_name,
        }


@dataclass(frozen=True)
class OutputFormat:
    format_id: str
    media_type: str
    page_size_id: str

    def __post_init__(self) -> None:
        validate_identifier(self.format_id, "format_id")
        validate_media_type(self.media_type)
        if self.media_type != "application/pdf":
            raise ValueError(
                "Phase 1 output formats support only media_type application/pdf."
            )
        validate_identifier(self.page_size_id, "page_size_id")
        if self.page_size_id not in {"a4", "letter", "tablet_4_3"}:
            raise ValueError("page_size_id must be a4, letter, or tablet_4_3.")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "OutputFormat":
        require_object_fields(
            data, ("format_id", "media_type", "page_size_id"), label="output format"
        )
        return cls(data["format_id"], data["media_type"], data["page_size_id"])

    def to_dict(self) -> Dict[str, str]:
        return {
            "format_id": self.format_id,
            "media_type": self.media_type,
            "page_size_id": self.page_size_id,
        }


@dataclass(frozen=True)
class CanonicalSection:
    section_id: str
    section_type: str
    title: str = ""
    fields: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        validate_identifier(self.section_id, "section_id")
        validate_identifier(self.section_type, "section_type")
        if not isinstance(self.title, str):
            raise TypeError("Section title must be a string.")
        if not isinstance(self.fields, Mapping):
            raise TypeError("Section fields must be a mapping.")
        object.__setattr__(self, "fields", freeze_json(self.fields, "section fields"))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CanonicalSection":
        require_object_fields(
            data, ("section_id", "section_type", "title", "fields"), label="section"
        )
        return cls(
            section_id=data["section_id"],
            section_type=data["section_type"],
            title=data.get("title", ""),
            fields=data.get("fields", {}),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "section_id": self.section_id,
            "section_type": self.section_type,
            "title": self.title,
            "fields": thaw_json(self.fields),
        }


@dataclass(frozen=True)
class CanonicalPage:
    page_id: str
    page_type: str
    title: str
    sections: Tuple[CanonicalSection, ...]
    subtitle: Optional[str] = None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        validate_identifier(self.page_id, "page_id")
        validate_identifier(self.page_type, "page_type")
        if not isinstance(self.title, str) or not self.title:
            raise ValueError("Page title must be a non-empty string.")
        if self.subtitle is not None and not isinstance(self.subtitle, str):
            raise TypeError("Page subtitle must be a string or None.")
        sections = tuple(self.sections)
        if not sections:
            raise ValueError("Canonical page '{}' must include a section.".format(self.page_id))
        if any(not isinstance(item, CanonicalSection) for item in sections):
            raise TypeError("Canonical page sections must be CanonicalSection values.")
        if len(sections) > MAX_SECTIONS_PER_PAGE:
            raise ValueError(
                "Canonical pages support at most {} sections.".format(
                    MAX_SECTIONS_PER_PAGE
                )
            )
        require_unique([item.section_id for item in sections], "section_id")
        if not isinstance(self.metadata, Mapping):
            raise TypeError("Page metadata must be a mapping.")
        object.__setattr__(self, "sections", sections)
        object.__setattr__(self, "metadata", freeze_json(self.metadata, "page metadata"))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CanonicalPage":
        require_object_fields(
            data,
            ("page_id", "page_type", "title", "subtitle", "sections", "metadata"),
            label="page",
        )
        return cls(
            page_id=data["page_id"],
            page_type=data["page_type"],
            title=data["title"],
            subtitle=data.get("subtitle"),
            sections=tuple(CanonicalSection.from_dict(item) for item in data.get("sections", ())),
            metadata=data.get("metadata", {}),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "page_id": self.page_id,
            "page_type": self.page_type,
            "title": self.title,
            "subtitle": self.subtitle,
            "sections": [item.to_dict() for item in self.sections],
            "metadata": thaw_json(self.metadata),
        }


@dataclass(frozen=True)
class InventoryEntry:
    page: CanonicalPage
    repeat: int = 1

    def __post_init__(self) -> None:
        if not isinstance(self.page, CanonicalPage):
            raise TypeError("Inventory page must be a CanonicalPage.")
        if isinstance(self.repeat, bool) or not isinstance(self.repeat, int) or self.repeat < 1:
            raise ValueError("Inventory repeat must be a positive integer.")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "InventoryEntry":
        require_object_fields(data, ("page", "repeat"), label="inventory entry")
        return cls(page=CanonicalPage.from_dict(data["page"]), repeat=data.get("repeat", 1))

    def to_dict(self) -> Dict[str, Any]:
        return {"page": self.page.to_dict(), "repeat": self.repeat}


@dataclass(frozen=True)
class NavigationLink:
    source_page_id: str
    target_page_id: str
    bounds: Tuple[float, float, float, float]
    label: str

    def __post_init__(self) -> None:
        validate_identifier(self.source_page_id, "source_page_id")
        validate_identifier(self.target_page_id, "target_page_id")
        raw_bounds = tuple(self.bounds)
        if any(
            isinstance(item, bool) or not isinstance(item, (int, float))
            for item in raw_bounds
        ):
            raise TypeError("Navigation bounds must contain only JSON numbers.")
        bounds = tuple(float(item) for item in raw_bounds)
        if len(bounds) != 4:
            raise ValueError("Navigation bounds must contain x, y, width, and height.")
        if any(not math.isfinite(item) for item in bounds):
            raise ValueError("Navigation bounds cannot contain non-finite values.")
        if bounds[0] < 0 or bounds[1] < 0 or bounds[2] <= 0 or bounds[3] <= 0:
            raise ValueError("Navigation bounds require non-negative x/y and positive width/height.")
        if bounds[0] + bounds[2] > 1 or bounds[1] + bounds[3] > 1:
            raise ValueError("Navigation bounds must fit within normalized page coordinates.")
        if not isinstance(self.label, str) or not self.label.strip():
            raise ValueError("Navigation label must not be empty.")
        object.__setattr__(self, "bounds", bounds)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "NavigationLink":
        require_object_fields(
            data,
            ("source_page_id", "target_page_id", "bounds", "label"),
            label="navigation link",
        )
        return cls(
            source_page_id=data["source_page_id"],
            target_page_id=data["target_page_id"],
            bounds=tuple(data["bounds"]),
            label=data["label"],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_page_id": self.source_page_id,
            "target_page_id": self.target_page_id,
            "bounds": list(self.bounds),
            "label": self.label,
        }


@dataclass(frozen=True)
class AssetInput:
    asset_id: str
    path: str
    origin: str
    license: str
    usage_scope: str = "product_embedded"

    def __post_init__(self) -> None:
        validate_identifier(self.asset_id, "asset_id")
        object.__setattr__(self, "path", validate_relative_path(self.path, "asset path"))
        if not isinstance(self.origin, str) or not self.origin.strip():
            raise ValueError("Asset origin must be explicitly provided.")
        object.__setattr__(self, "license", validate_license(self.license, "asset license"))
        allowed_scopes = {
            "customer_file_redistributed",
            "product_embedded",
            "marketing_only",
            "source_only",
        }
        if self.usage_scope not in allowed_scopes:
            raise ValueError(
                "Asset usage_scope must be one of: {}.".format(", ".join(sorted(allowed_scopes)))
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AssetInput":
        require_object_fields(
            data,
            ("asset_id", "path", "origin", "license"),
            optional=("usage_scope",),
            label="asset input",
        )
        return cls(
            asset_id=data["asset_id"],
            path=data["path"],
            origin=data["origin"],
            license=data.get("license"),
            usage_scope=data.get("usage_scope", "product_embedded"),
        )

    def to_dict(self) -> Dict[str, str]:
        return {
            "asset_id": self.asset_id,
            "path": self.path,
            "origin": self.origin,
            "license": self.license,
            "usage_scope": self.usage_scope,
        }


@dataclass(frozen=True)
class DesignIntent:
    product_family_id: str
    niche_profile_id: str
    preferred_design_profile_ids: Tuple[str, ...]
    format_adapter_ids: Tuple[str, ...]
    autonomous: bool = False

    def __post_init__(self) -> None:
        validate_identifier(self.product_family_id, "product_family_id")
        validate_identifier(self.niche_profile_id, "niche_profile_id")
        profiles = tuple(self.preferred_design_profile_ids)
        adapters = tuple(self.format_adapter_ids)
        if any(not isinstance(item, str) for item in profiles):
            raise TypeError("preferred_design_profile_ids must contain strings.")
        if any(not isinstance(item, str) for item in adapters):
            raise TypeError("format_adapter_ids must contain strings.")
        for profile_id in profiles:
            validate_identifier(profile_id, "design_profile_id")
        for adapter_id in adapters:
            validate_identifier(adapter_id, "format_adapter_id")
        if not adapters:
            raise ValueError("Design intent requires at least one format adapter.")
        require_unique(list(profiles), "design profile id")
        require_unique(list(adapters), "format adapter id")
        if not isinstance(self.autonomous, bool):
            raise TypeError("autonomous must be a boolean.")
        object.__setattr__(self, "preferred_design_profile_ids", profiles)
        object.__setattr__(self, "format_adapter_ids", adapters)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DesignIntent":
        require_object_fields(
            data,
            (
                "product_family_id",
                "niche_profile_id",
                "preferred_design_profile_ids",
                "format_adapter_ids",
                "autonomous",
            ),
            label="design intent",
        )
        return cls(
            product_family_id=data["product_family_id"],
            niche_profile_id=data["niche_profile_id"],
            preferred_design_profile_ids=tuple(
                data.get("preferred_design_profile_ids", ())
            ),
            format_adapter_ids=tuple(data.get("format_adapter_ids", ())),
            autonomous=data.get("autonomous", False),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "product_family_id": self.product_family_id,
            "niche_profile_id": self.niche_profile_id,
            "preferred_design_profile_ids": list(
                self.preferred_design_profile_ids
            ),
            "format_adapter_ids": list(self.format_adapter_ids),
            "autonomous": self.autonomous,
        }


@dataclass(frozen=True)
class ProductSpecification:
    schema_version: str
    revision: str
    purpose: SpecPurpose
    identity: ProductIdentity
    declared_page_count: int
    formats: Tuple[OutputFormat, ...]
    inventory: Tuple[InventoryEntry, ...]
    theme: Mapping[str, Any]
    capabilities: Tuple[str, ...] = ()
    navigation: Tuple[NavigationLink, ...] = ()
    requested_claim_ids: Tuple[str, ...] = ()
    assets: Tuple[AssetInput, ...] = ()
    design_intent: Optional[DesignIntent] = None

    def __post_init__(self) -> None:
        if self.schema_version != CURRENT_SCHEMA_VERSION:
            raise ValueError(
                "Unsupported schema_version '{}'; expected '{}'.".format(
                    self.schema_version, CURRENT_SCHEMA_VERSION
                )
            )
        validate_identifier(self.revision, "revision")
        if not isinstance(self.identity, ProductIdentity):
            raise TypeError("identity must be a ProductIdentity.")
        if (
            isinstance(self.declared_page_count, bool)
            or not isinstance(self.declared_page_count, int)
            or self.declared_page_count < 1
        ):
            raise ValueError("declared_page_count must be a positive integer.")
        if self.declared_page_count > MAX_PAGE_COUNT:
            raise ValueError(
                "declared_page_count cannot exceed {} pages.".format(MAX_PAGE_COUNT)
            )
        purpose = self.purpose if isinstance(self.purpose, SpecPurpose) else SpecPurpose(self.purpose)
        object.__setattr__(self, "purpose", purpose)
        formats = tuple(self.formats)
        inventory = tuple(self.inventory)
        capabilities = tuple(self.capabilities)
        navigation = tuple(self.navigation)
        claims = tuple(self.requested_claim_ids)
        assets = tuple(self.assets)
        if not formats:
            raise ValueError("Product specification must declare at least one output format.")
        if not inventory:
            raise ValueError("Product specification must declare at least one inventory entry.")
        if len(formats) > MAX_FORMATS:
            raise ValueError("Product specification supports at most {} formats.".format(MAX_FORMATS))
        if (
            purpose is SpecPurpose.FOUNDATION_FIXTURE
            and len(formats) > MAX_FOUNDATION_FORMATS
        ):
            raise ValueError(
                "Foundation fixtures support at most {} formats.".format(
                    MAX_FOUNDATION_FORMATS
                )
            )
        if len(inventory) > MAX_INVENTORY_ENTRIES:
            raise ValueError(
                "Product specification supports at most {} inventory entries.".format(
                    MAX_INVENTORY_ENTRIES
                )
            )
        if len(navigation) > MAX_NAVIGATION_LINKS:
            raise ValueError(
                "Product specification supports at most {} navigation links.".format(
                    MAX_NAVIGATION_LINKS
                )
            )
        if len(assets) > MAX_ASSETS:
            raise ValueError("Product specification supports at most {} assets.".format(MAX_ASSETS))
        if self.declared_page_count * len(formats) > MAX_RENDERED_PAGE_RASTERS:
            raise ValueError(
                "Product specification exceeds the {} rendered-page limit.".format(
                    MAX_RENDERED_PAGE_RASTERS
                )
            )
        if any(not isinstance(item, OutputFormat) for item in formats):
            raise TypeError("formats must contain only OutputFormat values.")
        if any(not isinstance(item, InventoryEntry) for item in inventory):
            raise TypeError("inventory must contain only InventoryEntry values.")
        if any(not isinstance(item, NavigationLink) for item in navigation):
            raise TypeError("navigation must contain only NavigationLink values.")
        if any(not isinstance(item, AssetInput) for item in assets):
            raise TypeError("assets must contain only AssetInput values.")
        if self.design_intent is not None and not isinstance(
            self.design_intent, DesignIntent
        ):
            raise TypeError("design_intent must be a DesignIntent or null.")
        require_unique([item.format_id for item in formats], "format_id")
        require_unique([item.page.page_id for item in inventory], "page_id")
        require_unique(list(capabilities), "capability")
        require_unique(list(claims), "claim id")
        require_unique([item.asset_id for item in assets], "asset_id")
        require_unique(
            [
                (item.source_page_id, item.target_page_id, item.bounds, item.label)
                for item in navigation
            ],
            "navigation link",
        )
        actual_page_count = sum(item.repeat for item in inventory)
        if self.declared_page_count != actual_page_count:
            raise ValueError(
                "declared_page_count {} contradicts inventory page count {}.".format(
                    self.declared_page_count, actual_page_count
                )
            )
        validate_capabilities(capabilities)
        validate_requested_claim_ids(claims)
        validate_claim_capability_support(claims, capabilities)
        page_ids = {item.page.page_id for item in inventory}
        for link in navigation:
            if link.source_page_id not in page_ids:
                raise ValueError(
                    "Navigation source_page_id '{}' does not exist in inventory.".format(
                        link.source_page_id
                    )
                )
            if link.target_page_id not in page_ids:
                raise ValueError(
                    "Navigation target_page_id '{}' does not exist in inventory.".format(
                        link.target_page_id
                    )
                )
        if navigation and "internal_navigation" not in capabilities and "hyperlinked_pdf" not in capabilities:
            raise ValueError("Navigation links require an internal_navigation capability.")
        if self.design_intent is not None:
            format_ids = tuple(item.format_id for item in formats)
            adapter_format_ids = tuple(
                item.rsplit(".v", 1)[0]
                if ".v" in item and item.rsplit(".v", 1)[1].isdigit()
                else item
                for item in self.design_intent.format_adapter_ids
            )
            if set(adapter_format_ids) != set(format_ids):
                raise ValueError(
                    "Design intent format adapters must cover specification format_id values."
                )
        if not isinstance(self.theme, Mapping):
            raise TypeError("theme must be a mapping.")
        object.__setattr__(self, "formats", formats)
        object.__setattr__(self, "inventory", inventory)
        object.__setattr__(self, "theme", freeze_json(self.theme, "theme"))
        object.__setattr__(self, "capabilities", capabilities)
        object.__setattr__(self, "navigation", navigation)
        object.__setattr__(self, "requested_claim_ids", claims)
        object.__setattr__(self, "assets", assets)

    @property
    def actual_page_count(self) -> int:
        return sum(item.repeat for item in self.inventory)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProductSpecification":
        require_object_fields(
            data,
            (
                "schema_version",
                "revision",
                "purpose",
                "identity",
                "declared_page_count",
                "formats",
                "inventory",
                "theme",
                "capabilities",
                "navigation",
                "requested_claim_ids",
                "assets",
            ),
            optional=("design_intent",),
            label="product specification",
        )
        return cls(
            schema_version=data["schema_version"],
            revision=data["revision"],
            purpose=SpecPurpose(data["purpose"]),
            identity=ProductIdentity.from_dict(data["identity"]),
            declared_page_count=data["declared_page_count"],
            formats=tuple(OutputFormat.from_dict(item) for item in data.get("formats", ())),
            inventory=tuple(InventoryEntry.from_dict(item) for item in data.get("inventory", ())),
            theme=data.get("theme", {}),
            capabilities=tuple(data.get("capabilities", ())),
            navigation=tuple(NavigationLink.from_dict(item) for item in data.get("navigation", ())),
            requested_claim_ids=tuple(data.get("requested_claim_ids", ())),
            assets=tuple(AssetInput.from_dict(item) for item in data.get("assets", ())),
            design_intent=(
                DesignIntent.from_dict(data["design_intent"])
                if data.get("design_intent") is not None
                else None
            ),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "revision": self.revision,
            "purpose": self.purpose.value,
            "identity": self.identity.to_dict(),
            "declared_page_count": self.declared_page_count,
            "formats": [item.to_dict() for item in self.formats],
            "inventory": [item.to_dict() for item in self.inventory],
            "theme": thaw_json(self.theme),
            "capabilities": list(self.capabilities),
            "navigation": [item.to_dict() for item in self.navigation],
            "requested_claim_ids": list(self.requested_claim_ids),
            "assets": [item.to_dict() for item in self.assets],
            "design_intent": (
                self.design_intent.to_dict()
                if self.design_intent is not None
                else None
            ),
        }
