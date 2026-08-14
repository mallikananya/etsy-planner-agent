"""Closed, immutable contracts for one verified Etsy release candidate."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from types import MappingProxyType
from typing import Any, ClassVar, Dict, Mapping, Sequence, Tuple

from planner_generator.artifacts.hashing import canonical_sha256
from planner_generator.product_specification.validation import (
    require_object_fields,
    validate_identifier,
    validate_sha256,
)


def _closed(data: Mapping[str, Any], fields: Sequence[str], label: str) -> None:
    try:
        require_object_fields(data, fields, label=label)
    except ValueError as exc:
        message = str(exc)
        if message.startswith("Unexpected"):
            raise ValueError("{} contains unknown fields: {}".format(label, message.split(":", 1)[-1].strip())) from exc
        raise


def _text(value: object, field: str, *, max_length: int | None = None) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("{} must be non-empty text.".format(field))
    normalized = " ".join(value.split())
    if max_length is not None and len(normalized) > max_length:
        raise ValueError("{} exceeds {} characters.".format(field, max_length))
    return normalized


def _relative_path(value: object, field: str) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError("{} must stay inside the explicit artifact root.".format(field))
    parts = value.split("/")
    if value.startswith("/") or any(part in {"", ".", ".."} for part in parts):
        raise ValueError("{} must stay inside the explicit artifact root.".format(field))
    return value


def _positive_int(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError("{} must be a positive integer.".format(field))
    return value


@dataclass(frozen=True)
class CustomerFile:
    artifact_id: str
    path: str
    content_hash: str
    file_size: int
    upload_name: str
    upload_order: int

    FIELDS: ClassVar[Tuple[str, ...]] = (
        "artifact_id", "path", "content_hash", "file_size", "upload_name", "upload_order"
    )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CustomerFile":
        _closed(data, cls.FIELDS, "customer file")
        file_size = data["file_size"]
        if isinstance(file_size, bool) or not isinstance(file_size, int) or file_size < 1:
            raise ValueError("customer file_size must be a positive integer.")
        upload_name = _text(data["upload_name"], "customer upload_name", max_length=70)
        if "/" in upload_name or "\\" in upload_name:
            raise ValueError("customer upload_name must be a customer-facing base name.")
        return cls(
            artifact_id=validate_identifier(data["artifact_id"], "customer artifact_id"),
            path=_relative_path(data["path"], "customer file path"),
            content_hash=validate_sha256(data["content_hash"], "customer content_hash"),
            file_size=file_size,
            upload_name=upload_name,
            upload_order=_positive_int(data["upload_order"], "customer upload_order"),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "artifact_id": self.artifact_id,
            "path": self.path,
            "content_hash": self.content_hash,
            "file_size": self.file_size,
            "upload_name": self.upload_name,
            "upload_order": self.upload_order,
        }


@dataclass(frozen=True)
class ListingImage:
    artifact_id: str
    path: str
    content_hash: str
    width: int
    height: int
    upload_order: int
    role: str

    FIELDS: ClassVar[Tuple[str, ...]] = (
        "artifact_id", "path", "content_hash", "width", "height", "upload_order", "role"
    )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ListingImage":
        _closed(data, cls.FIELDS, "listing image")
        return cls(
            artifact_id=validate_identifier(data["artifact_id"], "image artifact_id"),
            path=_relative_path(data["path"], "listing image path"),
            content_hash=validate_sha256(data["content_hash"], "image content_hash"),
            width=_positive_int(data["width"], "image width"),
            height=_positive_int(data["height"], "image height"),
            upload_order=_positive_int(data["upload_order"], "image upload_order"),
            role=validate_identifier(data["role"], "image role"),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "artifact_id": self.artifact_id,
            "path": self.path,
            "content_hash": self.content_hash,
            "width": self.width,
            "height": self.height,
            "upload_order": self.upload_order,
            "role": self.role,
        }


@dataclass(frozen=True)
class ListingFacts:
    title: str
    description: str
    tags: Tuple[str, ...]
    category: str
    attributes: Mapping[str, str]
    price_recommendation: str
    quantity: int
    digital_product: bool

    FIELDS: ClassVar[Tuple[str, ...]] = (
        "title", "description", "tags", "category", "attributes",
        "price_recommendation", "quantity", "digital_product",
    )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ListingFacts":
        _closed(data, cls.FIELDS, "listing")
        raw_tags = data["tags"]
        if isinstance(raw_tags, str) or not isinstance(raw_tags, (list, tuple)) or len(raw_tags) != 13:
            raise ValueError("listing must contain exactly 13 tags.")
        tags = tuple(_text(item, "listing tag", max_length=20).lower() for item in raw_tags)
        if len(set(tags)) != 13:
            raise ValueError("listing tags contain a duplicate value.")
        attributes = data["attributes"]
        if not isinstance(attributes, Mapping):
            raise TypeError("listing attributes must be a mapping.")
        normalized_attributes = {
            _text(key, "attribute key"): _text(value, "attribute value")
            for key, value in attributes.items()
        }
        if not normalized_attributes:
            raise ValueError("listing attributes cannot be empty.")
        price = _text(data["price_recommendation"], "price_recommendation")
        try:
            if Decimal(price) <= 0:
                raise ValueError
        except (InvalidOperation, ValueError) as exc:
            raise ValueError("price_recommendation must be a positive decimal amount.") from exc
        if data["digital_product"] is not True:
            raise ValueError("release candidates must be digital products.")
        return cls(
            title=_text(data["title"], "listing title", max_length=140),
            description=_text(data["description"], "listing description"),
            tags=tags,
            category=validate_identifier(data["category"], "listing category"),
            attributes=MappingProxyType(dict(sorted(normalized_attributes.items()))),
            price_recommendation=price,
            quantity=_positive_int(data["quantity"], "listing quantity"),
            digital_product=True,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "description": self.description,
            "tags": list(self.tags),
            "category": self.category,
            "attributes": dict(self.attributes),
            "price_recommendation": self.price_recommendation,
            "quantity": self.quantity,
            "digital_product": self.digital_product,
        }


@dataclass(frozen=True)
class ArtifactBinding:
    artifact_id: str
    path: str
    content_hash: str
    file_size: int

    FIELDS: ClassVar[Tuple[str, ...]] = ("artifact_id", "path", "content_hash", "file_size")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ArtifactBinding":
        _closed(data, cls.FIELDS, "artifact binding")
        size = data["file_size"]
        if isinstance(size, bool) or not isinstance(size, int) or size < 1:
            raise ValueError("artifact file_size must be a positive integer.")
        return cls(
            artifact_id=validate_identifier(data["artifact_id"], "artifact_id"),
            path=_relative_path(data["path"], "artifact path"),
            content_hash=validate_sha256(data["content_hash"], "artifact content_hash"),
            file_size=size,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "artifact_id": self.artifact_id,
            "path": self.path,
            "content_hash": self.content_hash,
            "file_size": self.file_size,
        }


@dataclass(frozen=True)
class ClaimBinding:
    claim_evidence_ledger_id: str

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ClaimBinding":
        _closed(data, ("claim_evidence_ledger_id",), "claims")
        return cls(validate_identifier(data["claim_evidence_ledger_id"], "claim_evidence_ledger_id"))

    def to_dict(self) -> Dict[str, str]:
        return {"claim_evidence_ledger_id": self.claim_evidence_ledger_id}


@dataclass(frozen=True)
class QualityBindings:
    product_qa_report_id: str
    visual_qa_report_id: str
    copy_qa_report_id: str
    asset_qa_report_id: str
    etsy_preflight_report_id: str

    FIELDS: ClassVar[Tuple[str, ...]] = (
        "product_qa_report_id", "visual_qa_report_id", "copy_qa_report_id",
        "asset_qa_report_id", "etsy_preflight_report_id",
    )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "QualityBindings":
        _closed(data, cls.FIELDS, "quality")
        return cls(*(validate_identifier(data[field], field) for field in cls.FIELDS))

    def to_dict(self) -> Dict[str, str]:
        return {field: getattr(self, field) for field in self.FIELDS}


@dataclass(frozen=True)
class ApprovalRequirement:
    required_action: str

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ApprovalRequirement":
        _closed(data, ("required_action",), "approval")
        if data["required_action"] != "final_etsy_draft_approval":
            raise ValueError("approval.required_action must be final_etsy_draft_approval.")
        return cls("final_etsy_draft_approval")

    def to_dict(self) -> Dict[str, str]:
        return {"required_action": self.required_action}


@dataclass(frozen=True)
class AssetBindings:
    license_report_id: str

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AssetBindings":
        _closed(data, ("license_report_id",), "assets")
        return cls(validate_identifier(data["license_report_id"], "license_report_id"))

    def to_dict(self) -> Dict[str, str]:
        return {"license_report_id": self.license_report_id}


@dataclass(frozen=True)
class ReleaseCandidate:
    schema_version: str
    release_id: str
    product_id: str
    product_revision: int
    run_id: str
    specification_hash: str
    release_status: str
    customer_files: Tuple[CustomerFile, ...]
    listing_images: Tuple[ListingImage, ...]
    listing: ListingFacts
    instructions: ArtifactBinding
    claims: ClaimBinding
    quality: QualityBindings
    approval: ApprovalRequirement
    assets: AssetBindings
    revision_history: Tuple[Any, ...]

    FIELDS: ClassVar[Tuple[str, ...]] = (
        "schema_version", "release_id", "product_id", "product_revision", "run_id",
        "specification_hash", "release_status", "customer_files", "listing_images",
        "listing", "instructions", "claims", "quality", "approval", "assets", "revision_history",
    )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ReleaseCandidate":
        _closed(data, cls.FIELDS, "release candidate")
        if data["schema_version"] != "1.0":
            raise ValueError("Unsupported release candidate schema_version.")
        if data["release_status"] != "verified":
            raise ValueError("release_status must be verified.")
        customer_files = tuple(CustomerFile.from_dict(item) for item in data["customer_files"])
        images = tuple(ListingImage.from_dict(item) for item in data["listing_images"])
        if not customer_files or len(customer_files) > 5:
            raise ValueError("release candidates require one through five customer files.")
        if not images or len(images) > 10:
            raise ValueError("release candidates require one through ten listing images.")
        _require_orders(customer_files, "customer file")
        _require_orders(images, "listing image")
        if images[0].role != "hero":
            raise ValueError("the first listing image must have role hero.")
        artifact_ids = tuple(item.artifact_id for item in customer_files) + tuple(
            item.artifact_id for item in images
        )
        if len(set(artifact_ids)) != len(artifact_ids):
            raise ValueError("release artifact IDs must be unique.")
        history = data["revision_history"]
        if isinstance(history, str) or not isinstance(history, (tuple, list)):
            raise TypeError("revision_history must be a sequence.")
        frozen_history = tuple(_freeze_json(item, "revision_history") for item in history)
        return cls(
            schema_version="1.0",
            release_id=validate_identifier(data["release_id"], "release_id"),
            product_id=validate_identifier(data["product_id"], "product_id"),
            product_revision=_positive_int(data["product_revision"], "product_revision"),
            run_id=validate_identifier(data["run_id"], "run_id"),
            specification_hash=validate_sha256(data["specification_hash"], "specification_hash"),
            release_status="verified",
            customer_files=customer_files,
            listing_images=images,
            listing=ListingFacts.from_dict(data["listing"]),
            instructions=ArtifactBinding.from_dict(data["instructions"]),
            claims=ClaimBinding.from_dict(data["claims"]),
            quality=QualityBindings.from_dict(data["quality"]),
            approval=ApprovalRequirement.from_dict(data["approval"]),
            assets=AssetBindings.from_dict(data["assets"]),
            revision_history=frozen_history,
        )

    @property
    def release_sha256(self) -> str:
        return canonical_sha256(self.to_dict())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "release_id": self.release_id,
            "product_id": self.product_id,
            "product_revision": self.product_revision,
            "run_id": self.run_id,
            "specification_hash": self.specification_hash,
            "release_status": self.release_status,
            "customer_files": [item.to_dict() for item in self.customer_files],
            "listing_images": [item.to_dict() for item in self.listing_images],
            "listing": self.listing.to_dict(),
            "instructions": self.instructions.to_dict(),
            "claims": self.claims.to_dict(),
            "quality": self.quality.to_dict(),
            "approval": self.approval.to_dict(),
            "assets": self.assets.to_dict(),
            "revision_history": [_thaw_json(item) for item in self.revision_history],
        }


def _require_orders(items: Sequence[object], label: str) -> None:
    orders = tuple(getattr(item, "upload_order") for item in items)
    if tuple(sorted(orders)) != tuple(range(1, len(items) + 1)) or tuple(orders) != tuple(sorted(orders)):
        raise ValueError("{} upload_order values must be contiguous and ordered.".format(label))


def _freeze_json(value: Any, field: str) -> Any:
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    if isinstance(value, Mapping):
        return MappingProxyType({str(key): _freeze_json(item, field) for key, item in value.items()})
    if isinstance(value, (tuple, list)):
        return tuple(_freeze_json(item, field) for item in value)
    raise TypeError("{} contains a non-JSON value.".format(field))


def _thaw_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw_json(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw_json(item) for item in value]
    return value
