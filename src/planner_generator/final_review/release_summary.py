"""One compact, hash-bound review package per product job."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar, Dict, Mapping, Optional, Tuple

from planner_generator.artifacts.hashing import canonical_sha256
from planner_generator.campaign.io import sha256_bytes
from planner_generator.product_specification.validation import (
    require_object_fields,
    require_unique,
    validate_identifier,
    validate_sha256,
)


def _identifiers(values: object, field_name: str, *, allow_empty: bool = False) -> Tuple[str, ...]:
    if isinstance(values, str) or not isinstance(values, (tuple, list)):
        raise TypeError("{} must be a sequence of identifiers.".format(field_name))
    normalized = tuple(validate_identifier(item, field_name) for item in values)
    if not allow_empty and not normalized:
        raise ValueError("{} cannot be empty.".format(field_name))
    require_unique(normalized, field_name)
    return tuple(sorted(normalized))


def release_package_id(product_id: str, revision: int) -> str:
    """Return the deterministic package coordinate for one immutable product revision."""
    product = validate_identifier(product_id, "product_id")
    if isinstance(revision, bool) or not isinstance(revision, int) or revision < 1:
        raise ValueError("revision must be a positive integer.")
    raw = "{}-r{}".format(product, revision)
    if len(raw) <= 64:
        return validate_identifier(raw, "package_id")
    digest = sha256_bytes(raw.encode("utf-8"))[:12]
    return validate_identifier("{}-{}".format(raw[:51].rstrip("-."), digest), "package_id")


@dataclass(frozen=True)
class ReleaseReviewPackage:
    schema_version: str
    package_id: str
    package_kind: str
    job_id: str
    job_history_sha256: str
    product_id: str
    product_name: str
    collection_id: str
    product_family: str
    target_buyer: str
    hero_artifact_id: Optional[str]
    carousel_contact_sheet_artifact_id: Optional[str]
    product_contact_sheet_artifact_id: Optional[str]
    included_formats: Tuple[str, ...]
    verified_claim_ids: Tuple[str, ...]
    page_count: int
    file_count: int
    price_minor_units: int
    currency: str
    overall_qa_score_basis_points: int
    warning_codes: Tuple[str, ...]
    revision_count: int
    release_candidate_artifact_id: Optional[str]
    required_report_artifact_ids: Tuple[str, ...]
    production_ready: bool

    FIELDS: ClassVar[Tuple[str, ...]] = (
        "schema_version", "package_id", "package_kind", "job_id", "job_history_sha256",
        "product_id", "product_name", "collection_id", "product_family", "target_buyer",
        "hero_artifact_id", "carousel_contact_sheet_artifact_id", "product_contact_sheet_artifact_id",
        "included_formats", "verified_claim_ids", "page_count", "file_count", "price_minor_units",
        "currency", "overall_qa_score_basis_points", "warning_codes", "revision_count",
        "release_candidate_artifact_id", "required_report_artifact_ids", "production_ready",
        "package_sha256",
    )

    def __post_init__(self) -> None:
        if self.schema_version != "1.0":
            raise ValueError("Unsupported release review package schema_version.")
        if self.package_kind not in {"production_release_candidate", "fixture_escalation"}:
            raise ValueError("package_kind must be production_release_candidate or fixture_escalation.")
        for field_name in ("package_id", "job_id", "product_id", "collection_id", "product_family"):
            object.__setattr__(self, field_name, validate_identifier(getattr(self, field_name), field_name))
        object.__setattr__(self, "job_history_sha256", validate_sha256(self.job_history_sha256, "job_history_sha256"))
        for field_name in ("product_name", "target_buyer"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError("{} must be non-empty.".format(field_name))
            object.__setattr__(self, field_name, " ".join(value.split()))
        for field_name in (
            "hero_artifact_id",
            "carousel_contact_sheet_artifact_id",
            "product_contact_sheet_artifact_id",
            "release_candidate_artifact_id",
        ):
            value = getattr(self, field_name)
            if value is not None:
                object.__setattr__(self, field_name, validate_identifier(value, field_name))
        object.__setattr__(self, "included_formats", _identifiers(self.included_formats, "included_formats"))
        object.__setattr__(
            self,
            "verified_claim_ids",
            _identifiers(self.verified_claim_ids, "verified_claim_ids", allow_empty=not self.production_ready),
        )
        for field_name in ("page_count", "file_count", "price_minor_units", "revision_count"):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError("{} must be a non-negative integer.".format(field_name))
        if not isinstance(self.currency, str) or len(self.currency) != 3 or not self.currency.isupper():
            raise ValueError("currency must be a three-letter uppercase code.")
        if (
            isinstance(self.overall_qa_score_basis_points, bool)
            or not isinstance(self.overall_qa_score_basis_points, int)
            or not 0 <= self.overall_qa_score_basis_points <= 10000
        ):
            raise ValueError("overall_qa_score_basis_points must be from 0 through 10000.")
        object.__setattr__(
            self,
            "warning_codes",
            _identifiers(self.warning_codes, "warning_codes", allow_empty=True),
        )
        object.__setattr__(
            self,
            "required_report_artifact_ids",
            _identifiers(
                self.required_report_artifact_ids,
                "required_report_artifact_ids",
                allow_empty=not self.production_ready,
            ),
        )
        if not isinstance(self.production_ready, bool):
            raise TypeError("production_ready must be boolean.")
        if self.production_ready:
            required_values = (
                self.hero_artifact_id,
                self.carousel_contact_sheet_artifact_id,
                self.product_contact_sheet_artifact_id,
                self.release_candidate_artifact_id,
            )
            if any(value is None for value in required_values):
                raise ValueError("Production-ready packages require all review and release artifact IDs.")
            if self.package_kind != "production_release_candidate" or self.warning_codes:
                raise ValueError("Production-ready packages cannot be fixtures or carry unresolved warnings.")

    @property
    def package_sha256(self) -> str:
        return canonical_sha256(self._payload())

    def _payload(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "package_id": self.package_id,
            "package_kind": self.package_kind,
            "job_id": self.job_id,
            "job_history_sha256": self.job_history_sha256,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "collection_id": self.collection_id,
            "product_family": self.product_family,
            "target_buyer": self.target_buyer,
            "hero_artifact_id": self.hero_artifact_id,
            "carousel_contact_sheet_artifact_id": self.carousel_contact_sheet_artifact_id,
            "product_contact_sheet_artifact_id": self.product_contact_sheet_artifact_id,
            "included_formats": list(self.included_formats),
            "verified_claim_ids": list(self.verified_claim_ids),
            "page_count": self.page_count,
            "file_count": self.file_count,
            "price_minor_units": self.price_minor_units,
            "currency": self.currency,
            "overall_qa_score_basis_points": self.overall_qa_score_basis_points,
            "warning_codes": list(self.warning_codes),
            "revision_count": self.revision_count,
            "release_candidate_artifact_id": self.release_candidate_artifact_id,
            "required_report_artifact_ids": list(self.required_report_artifact_ids),
            "production_ready": self.production_ready,
        }

    def to_dict(self) -> Dict[str, Any]:
        payload = self._payload()
        payload["package_sha256"] = self.package_sha256
        return payload

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ReleaseReviewPackage":
        require_object_fields(data, cls.FIELDS, label="release review package")
        package = cls(
            schema_version=data["schema_version"],
            package_id=data["package_id"],
            package_kind=data["package_kind"],
            job_id=data["job_id"],
            job_history_sha256=data["job_history_sha256"],
            product_id=data["product_id"],
            product_name=data["product_name"],
            collection_id=data["collection_id"],
            product_family=data["product_family"],
            target_buyer=data["target_buyer"],
            hero_artifact_id=data["hero_artifact_id"],
            carousel_contact_sheet_artifact_id=data["carousel_contact_sheet_artifact_id"],
            product_contact_sheet_artifact_id=data["product_contact_sheet_artifact_id"],
            included_formats=tuple(data["included_formats"]),
            verified_claim_ids=tuple(data["verified_claim_ids"]),
            page_count=data["page_count"],
            file_count=data["file_count"],
            price_minor_units=data["price_minor_units"],
            currency=data["currency"],
            overall_qa_score_basis_points=data["overall_qa_score_basis_points"],
            warning_codes=tuple(data["warning_codes"]),
            revision_count=data["revision_count"],
            release_candidate_artifact_id=data["release_candidate_artifact_id"],
            required_report_artifact_ids=tuple(data["required_report_artifact_ids"]),
            production_ready=data["production_ready"],
        )
        if package.package_sha256 != data["package_sha256"]:
            raise ValueError("Release review package_sha256 does not match its contents.")
        return package
