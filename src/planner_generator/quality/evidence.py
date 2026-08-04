"""Evidence contracts that reject stale or unrelated claim support."""

from __future__ import annotations

from dataclasses import dataclass
from typing import (
    Any,
    ClassVar,
    Dict,
    Iterable,
    Mapping,
    Optional,
    Protocol,
    Sequence,
    Tuple,
    runtime_checkable,
)

from .models import SCHEMA_VERSION, validate_sha256


def _non_empty(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


@dataclass(frozen=True)
class ClaimEvidence:
    """Proof for one capability claim, bound to one exact generated artifact."""

    claim_id: str
    supported_capability: str
    product_revision: str
    spec_sha256: str
    artifact_id: str
    artifact_sha256: str
    evidence_kind: str
    page_numbers: Sequence[int] = ()
    schema_version: str = SCHEMA_VERSION

    CURRENT_SCHEMA_VERSION: ClassVar[str] = SCHEMA_VERSION

    def __post_init__(self) -> None:
        for field_name in (
            "claim_id",
            "supported_capability",
            "product_revision",
            "artifact_id",
            "evidence_kind",
        ):
            object.__setattr__(
                self, field_name, _non_empty(getattr(self, field_name), field_name)
            )
        object.__setattr__(
            self, "spec_sha256", validate_sha256(self.spec_sha256, "spec_sha256")
        )
        object.__setattr__(
            self,
            "artifact_sha256",
            validate_sha256(self.artifact_sha256, "artifact_sha256"),
        )
        page_numbers = tuple(self.page_numbers)
        if any(isinstance(page, bool) or not isinstance(page, int) or page < 1 for page in page_numbers):
            raise ValueError("page_numbers must contain only positive integers")
        if len(set(page_numbers)) != len(page_numbers):
            raise ValueError("page_numbers cannot contain duplicate pages")
        object.__setattr__(self, "page_numbers", tuple(sorted(page_numbers)))
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError(
                f"Unsupported evidence schema_version '{self.schema_version}'; "
                f"expected '{SCHEMA_VERSION}'"
            )

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ClaimEvidence":
        fields = {
            "schema_version",
            "claim_id",
            "supported_capability",
            "product_revision",
            "spec_sha256",
            "artifact_id",
            "artifact_sha256",
            "evidence_kind",
            "page_numbers",
        }
        if not isinstance(data, dict):
            raise ValueError("ClaimEvidence must be a mapping")
        missing = sorted(fields.difference(data))
        if missing:
            raise ValueError(f"ClaimEvidence is missing fields: {', '.join(missing)}")
        unexpected = sorted(set(data).difference(fields))
        if unexpected:
            raise ValueError(f"ClaimEvidence has unknown fields: {', '.join(unexpected)}")
        return cls(
            claim_id=data["claim_id"],
            supported_capability=data["supported_capability"],
            product_revision=data["product_revision"],
            spec_sha256=data["spec_sha256"],
            artifact_id=data["artifact_id"],
            artifact_sha256=data["artifact_sha256"],
            evidence_kind=data["evidence_kind"],
            page_numbers=data["page_numbers"],
            schema_version=data["schema_version"],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "claim_id": self.claim_id,
            "supported_capability": self.supported_capability,
            "product_revision": self.product_revision,
            "spec_sha256": self.spec_sha256,
            "artifact_id": self.artifact_id,
            "artifact_sha256": self.artifact_sha256,
            "evidence_kind": self.evidence_kind,
            "page_numbers": list(self.page_numbers),
        }


class EvidenceBindingError(ValueError):
    """Raised when claim evidence does not match the current product artifact."""


@runtime_checkable
class ArtifactDigest(Protocol):
    """Structural artifact shape accepted without importing canonical models."""

    artifact_id: str
    sha256: str


def verify_claim_evidence(
    evidence: ClaimEvidence,
    *,
    supported_capability: str,
    product_revision: str,
    spec_sha256: str,
    artifact_id: str,
    artifact_sha256: str,
    supported_capabilities: Optional[Iterable[str]] = None,
) -> bool:
    """Verify every binding dimension and raise on the first deterministic mismatch."""

    if supported_capabilities is not None:
        declared_capabilities = frozenset(supported_capabilities)
        if supported_capability not in declared_capabilities:
            raise EvidenceBindingError(
                f"Claim evidence '{evidence.claim_id}' does not match supported_capability: "
                "the capability is not declared by the current product"
            )
    actual = {
        "supported_capability": supported_capability,
        "product_revision": product_revision,
        "spec_sha256": spec_sha256,
        "artifact_id": artifact_id,
        "artifact_sha256": artifact_sha256,
    }
    for field_name in (
        "supported_capability",
        "product_revision",
        "spec_sha256",
        "artifact_id",
        "artifact_sha256",
    ):
        if getattr(evidence, field_name) != actual[field_name]:
            raise EvidenceBindingError(
                f"Claim evidence '{evidence.claim_id}' does not match {field_name}"
            )
    return True


def verify_claim_evidence_against_artifact(
    evidence: ClaimEvidence,
    artifact: object,
    *,
    supported_capability: str,
    product_revision: str,
    spec_sha256: str,
    supported_capabilities: Optional[Iterable[str]] = None,
) -> bool:
    """Verify against any read-only artifact object or mapping with ID/hash fields.

    Supported digest attributes are ``sha256``, ``content_sha256``, and
    ``artifact_sha256``. Supported identifier attributes are ``artifact_id``
    and ``id``. This deliberately avoids an import from the artifact package.
    """

    artifact_id = _read_binding_value(artifact, ("artifact_id", "id"))
    artifact_sha256 = _read_binding_value(
        artifact, ("sha256", "content_sha256", "artifact_sha256")
    )
    return verify_claim_evidence(
        evidence,
        supported_capability=supported_capability,
        product_revision=product_revision,
        spec_sha256=spec_sha256,
        artifact_id=artifact_id,
        artifact_sha256=artifact_sha256,
        supported_capabilities=supported_capabilities,
    )


def _read_binding_value(subject: object, names: Tuple[str, ...]) -> str:
    for name in names:
        if isinstance(subject, Mapping) and name in subject:
            return str(subject[name])
        value = getattr(subject, name, None)
        if value is not None:
            return str(value)
    supported = ", ".join(names)
    raise EvidenceBindingError(f"Artifact is missing a supported binding field: {supported}")
