"""Immutable opportunity input contracts."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, ClassVar, Dict, Mapping, Tuple

from planner_generator.product_specification.validation import (
    require_object_fields,
    require_unique,
    validate_identifier,
    validate_relative_path,
)


SCORE_DIMENSIONS = (
    "buyer_specificity",
    "market_relevance",
    "product_usefulness",
    "template_readiness",
    "format_support",
    "asset_readiness",
    "reference_support",
    "collection_fit",
    "differentiation",
    "commercial_potential",
    "generation_risk",
)


def _text(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("{} must be a non-empty string.".format(field_name))
    normalized = " ".join(value.split())
    if len(normalized) > 500:
        raise ValueError("{} cannot exceed 500 characters.".format(field_name))
    return normalized


def _identifiers(values: object, field_name: str, *, allow_empty: bool = False) -> Tuple[str, ...]:
    if isinstance(values, str) or not isinstance(values, (tuple, list)):
        raise TypeError("{} must be a sequence of identifiers.".format(field_name))
    normalized = tuple(validate_identifier(value, field_name) for value in values)
    if not allow_empty and not normalized:
        raise ValueError("{} cannot be empty.".format(field_name))
    require_unique(normalized, field_name)
    return tuple(sorted(normalized))


def _texts(values: object, field_name: str) -> Tuple[str, ...]:
    if isinstance(values, str) or not isinstance(values, (tuple, list)):
        raise TypeError("{} must be a sequence of strings.".format(field_name))
    normalized = tuple(_text(value, field_name) for value in values)
    if not normalized:
        raise ValueError("{} cannot be empty.".format(field_name))
    require_unique(normalized, field_name)
    return tuple(sorted(normalized))


def _basis_points(value: object, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 10000:
        raise ValueError("{} must be an integer from 0 through 10000.".format(field_name))
    return value


@dataclass(frozen=True)
class OpportunityCandidate:
    candidate_id: str
    product_id: str
    collection_id: str
    niche: str
    target_buyer: str
    product_family: str
    functional_job: str
    emotional_promise: str
    market_evidence: Tuple[str, ...]
    reference_pattern_ids: Tuple[str, ...]
    production_template_ids: Tuple[str, ...]
    supported_format_ids: Tuple[str, ...]
    asset_ids: Tuple[str, ...]
    expected_complexity: int
    commercial_confidence_basis_points: int
    similarity_to_existing_basis_points: int
    estimated_generation_cost_micros: int
    dimension_scores: Mapping[str, int]
    verified_manifest_path: str
    asset_ready: bool
    references_consistent: bool
    functionality_supported: bool
    legal_uncertainty: bool
    schema_version: str = "1.0"

    FIELDS: ClassVar[Tuple[str, ...]] = (
        "schema_version",
        "candidate_id",
        "product_id",
        "collection_id",
        "niche",
        "target_buyer",
        "product_family",
        "functional_job",
        "emotional_promise",
        "market_evidence",
        "reference_pattern_ids",
        "production_template_ids",
        "supported_format_ids",
        "asset_ids",
        "expected_complexity",
        "commercial_confidence_basis_points",
        "similarity_to_existing_basis_points",
        "estimated_generation_cost_micros",
        "dimension_scores",
        "verified_manifest_path",
        "asset_ready",
        "references_consistent",
        "functionality_supported",
        "legal_uncertainty",
    )

    def __post_init__(self) -> None:
        if self.schema_version != "1.0":
            raise ValueError("Unsupported opportunity candidate schema_version.")
        for field_name in (
            "candidate_id",
            "product_id",
            "collection_id",
            "niche",
            "product_family",
        ):
            object.__setattr__(self, field_name, validate_identifier(getattr(self, field_name), field_name))
        for field_name in ("target_buyer", "functional_job", "emotional_promise"):
            object.__setattr__(self, field_name, _text(getattr(self, field_name), field_name))
        object.__setattr__(self, "market_evidence", _texts(self.market_evidence, "market_evidence"))
        for field_name in (
            "reference_pattern_ids",
            "supported_format_ids",
            "asset_ids",
        ):
            object.__setattr__(self, field_name, _identifiers(getattr(self, field_name), field_name))
        object.__setattr__(
            self,
            "production_template_ids",
            _identifiers(self.production_template_ids, "production_template_ids", allow_empty=True),
        )
        if (
            isinstance(self.expected_complexity, bool)
            or not isinstance(self.expected_complexity, int)
            or not 1 <= self.expected_complexity <= 5
        ):
            raise ValueError("expected_complexity must be an integer from 1 through 5.")
        for field_name in (
            "commercial_confidence_basis_points",
            "similarity_to_existing_basis_points",
        ):
            object.__setattr__(self, field_name, _basis_points(getattr(self, field_name), field_name))
        if (
            isinstance(self.estimated_generation_cost_micros, bool)
            or not isinstance(self.estimated_generation_cost_micros, int)
            or self.estimated_generation_cost_micros < 0
        ):
            raise ValueError("estimated_generation_cost_micros must be a non-negative integer.")
        if not isinstance(self.dimension_scores, Mapping):
            raise TypeError("dimension_scores must be a mapping.")
        if set(self.dimension_scores) != set(SCORE_DIMENSIONS):
            raise ValueError("dimension_scores must contain the exact Phase 6 scoring dimensions.")
        frozen_scores = {
            key: _basis_points(self.dimension_scores[key], "dimension_scores.{}".format(key))
            for key in SCORE_DIMENSIONS
        }
        object.__setattr__(self, "dimension_scores", MappingProxyType(frozen_scores))
        object.__setattr__(
            self,
            "verified_manifest_path",
            validate_relative_path(self.verified_manifest_path, "verified_manifest_path"),
        )
        for field_name in (
            "asset_ready",
            "references_consistent",
            "functionality_supported",
            "legal_uncertainty",
        ):
            if not isinstance(getattr(self, field_name), bool):
                raise TypeError("{} must be boolean.".format(field_name))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "OpportunityCandidate":
        try:
            require_object_fields(data, cls.FIELDS, label="opportunity candidate")
        except ValueError as error:
            raise ValueError(str(error).replace("opportunity candidate field", "opportunity candidate field")) from error
        return cls(
            schema_version=data["schema_version"],
            candidate_id=data["candidate_id"],
            product_id=data["product_id"],
            collection_id=data["collection_id"],
            niche=data["niche"],
            target_buyer=data["target_buyer"],
            product_family=data["product_family"],
            functional_job=data["functional_job"],
            emotional_promise=data["emotional_promise"],
            market_evidence=tuple(data["market_evidence"]),
            reference_pattern_ids=tuple(data["reference_pattern_ids"]),
            production_template_ids=tuple(data["production_template_ids"]),
            supported_format_ids=tuple(data["supported_format_ids"]),
            asset_ids=tuple(data["asset_ids"]),
            expected_complexity=data["expected_complexity"],
            commercial_confidence_basis_points=data["commercial_confidence_basis_points"],
            similarity_to_existing_basis_points=data["similarity_to_existing_basis_points"],
            estimated_generation_cost_micros=data["estimated_generation_cost_micros"],
            dimension_scores=data["dimension_scores"],
            verified_manifest_path=data["verified_manifest_path"],
            asset_ready=data["asset_ready"],
            references_consistent=data["references_consistent"],
            functionality_supported=data["functionality_supported"],
            legal_uncertainty=data["legal_uncertainty"],
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "candidate_id": self.candidate_id,
            "product_id": self.product_id,
            "collection_id": self.collection_id,
            "niche": self.niche,
            "target_buyer": self.target_buyer,
            "product_family": self.product_family,
            "functional_job": self.functional_job,
            "emotional_promise": self.emotional_promise,
            "market_evidence": list(self.market_evidence),
            "reference_pattern_ids": list(self.reference_pattern_ids),
            "production_template_ids": list(self.production_template_ids),
            "supported_format_ids": list(self.supported_format_ids),
            "asset_ids": list(self.asset_ids),
            "expected_complexity": self.expected_complexity,
            "commercial_confidence_basis_points": self.commercial_confidence_basis_points,
            "similarity_to_existing_basis_points": self.similarity_to_existing_basis_points,
            "estimated_generation_cost_micros": self.estimated_generation_cost_micros,
            "dimension_scores": dict(self.dimension_scores),
            "verified_manifest_path": self.verified_manifest_path,
            "asset_ready": self.asset_ready,
            "references_consistent": self.references_consistent,
            "functionality_supported": self.functionality_supported,
            "legal_uncertainty": self.legal_uncertainty,
        }


@dataclass(frozen=True)
class OpportunityQueue:
    candidates: Tuple[OpportunityCandidate, ...]
    schema_version: str = "1.0"

    def __post_init__(self) -> None:
        if self.schema_version != "1.0":
            raise ValueError("Unsupported opportunity queue schema_version.")
        candidates = tuple(self.candidates)
        if not candidates:
            raise ValueError("Opportunity queues cannot be empty.")
        if len(candidates) > 1000:
            raise ValueError("Opportunity queues cannot contain more than 1000 candidates.")
        if any(not isinstance(item, OpportunityCandidate) for item in candidates):
            raise TypeError("candidates must contain OpportunityCandidate values.")
        require_unique(tuple(item.candidate_id for item in candidates), "candidate_id")
        require_unique(tuple(item.product_id for item in candidates), "product_id")
        object.__setattr__(self, "candidates", tuple(sorted(candidates, key=lambda item: item.candidate_id)))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "OpportunityQueue":
        require_object_fields(data, ("schema_version", "candidates"), label="opportunity queue")
        return cls(
            schema_version=data["schema_version"],
            candidates=tuple(OpportunityCandidate.from_dict(item) for item in data["candidates"]),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "candidates": [item.to_dict() for item in self.candidates],
        }
