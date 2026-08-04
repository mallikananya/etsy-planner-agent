"""Immutable, hash-bound contracts for resolved product designs and selection audit."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Mapping, Sequence, Tuple

from planner_generator.artifacts.hashing import canonical_sha256
from planner_generator.product_specification.validation import freeze_json, thaw_json
from planner_generator.quality.models import QAResult


DESIGN_PLAN_SCHEMA_VERSION = "1.0"
SELECTION_REPORT_SCHEMA_VERSION = "1.0"


def _tuple(values: Sequence[str], field_name: str, *, allow_empty: bool = False) -> Tuple[str, ...]:
    items = tuple(values)
    if not allow_empty and not items:
        raise ValueError("{} cannot be empty.".format(field_name))
    if any(not isinstance(item, str) or not item for item in items):
        raise ValueError("{} must contain non-empty strings.".format(field_name))
    if len(items) != len(set(items)):
        raise ValueError("{} cannot contain duplicates.".format(field_name))
    return items


@dataclass(frozen=True)
class ResolvedRegion:
    region_id: str
    semantic_role: str
    bounds: Tuple[float, float, float, float]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "region_id": self.region_id,
            "semantic_role": self.semantic_role,
            "bounds": list(self.bounds),
        }


@dataclass(frozen=True)
class ResolvedScoreComponent:
    name: str
    points: int
    rationale: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "points": self.points,
            "rationale": self.rationale,
        }


@dataclass(frozen=True)
class ResolvedPageDesign:
    page_id: str
    page_role: str
    title: str
    template_id: str
    composition_variant: str
    semantic_fingerprint: str
    adapter_ids: Tuple[str, ...]
    score_basis_points: int
    score_components: Tuple[ResolvedScoreComponent, ...]
    density_range: Tuple[float, float]
    navigation_required: bool
    regions: Tuple[ResolvedRegion, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "adapter_ids", _tuple(self.adapter_ids, "adapter_ids"))
        object.__setattr__(self, "regions", tuple(self.regions))
        if not self.regions:
            raise ValueError("Resolved pages require at least one layout region.")
        components = tuple(self.score_components)
        if not components or any(
            not isinstance(item, ResolvedScoreComponent) for item in components
        ):
            raise TypeError("Resolved pages require score components.")
        if sum(item.points for item in components) != self.score_basis_points:
            raise ValueError("Resolved page score components do not equal its score.")
        object.__setattr__(self, "score_components", components)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "page_id": self.page_id,
            "page_role": self.page_role,
            "title": self.title,
            "template_id": self.template_id,
            "composition_variant": self.composition_variant,
            "semantic_fingerprint": self.semantic_fingerprint,
            "adapter_ids": list(self.adapter_ids),
            "score_basis_points": self.score_basis_points,
            "score_components": [item.to_dict() for item in self.score_components],
            "density_range": list(self.density_range),
            "navigation_required": self.navigation_required,
            "regions": [item.to_dict() for item in self.regions],
        }


@dataclass(frozen=True)
class ResolvedAssetBinding:
    asset_id: str
    content_sha256: str
    license_evidence_sha256: str
    relative_path: str
    usage_scope: str

    def to_dict(self) -> Dict[str, str]:
        return {
            "asset_id": self.asset_id,
            "content_sha256": self.content_sha256,
            "license_evidence_sha256": self.license_evidence_sha256,
            "relative_path": self.relative_path,
            "usage_scope": self.usage_scope,
        }


@dataclass(frozen=True)
class CandidateDesignPlan:
    candidate_id: str
    specification_sha256: str
    identity_sha256: str
    identity: Mapping[str, Any]
    family_id: str
    niche_id: str
    design_profile_id: str
    design_profile_sha256: str
    registry_sha256s: Mapping[str, str]
    scoring_policy_id: str
    palette: Tuple[str, ...]
    adapter_ids: Tuple[str, ...]
    pages: Tuple[ResolvedPageDesign, ...]
    asset_bindings: Tuple[ResolvedAssetBinding, ...]
    score_basis_points: int
    schema_version: str = DESIGN_PLAN_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != DESIGN_PLAN_SCHEMA_VERSION:
            raise ValueError("Unsupported resolved design plan schema_version.")
        object.__setattr__(self, "identity", freeze_json(self.identity, "resolved identity"))
        digests = freeze_json(self.registry_sha256s, "registry_sha256s")
        if not isinstance(digests, Mapping) or not digests:
            raise ValueError("Resolved design plans require registry SHA-256 bindings.")
        if any(
            not isinstance(value, str)
            or len(value) != 64
            or any(character not in "0123456789abcdef" for character in value)
            for value in digests.values()
        ):
            raise ValueError("registry_sha256s values must be lowercase SHA-256 digests.")
        object.__setattr__(self, "registry_sha256s", digests)
        if self.scoring_policy_id != "template-ranking.v1":
            raise ValueError("Unsupported template scoring policy.")
        object.__setattr__(self, "palette", _tuple(self.palette, "palette"))
        object.__setattr__(self, "adapter_ids", _tuple(self.adapter_ids, "adapter_ids"))
        pages = tuple(self.pages)
        if not pages:
            raise ValueError("Candidate design plans require pages.")
        page_ids = tuple(item.page_id for item in pages)
        if len(page_ids) != len(set(page_ids)):
            raise ValueError("Candidate design page IDs must be unique.")
        object.__setattr__(self, "pages", pages)
        bindings = tuple(sorted(self.asset_bindings, key=lambda item: item.asset_id))
        if len({item.asset_id for item in bindings}) != len(bindings):
            raise ValueError("Candidate design asset bindings must be unique.")
        object.__setattr__(self, "asset_bindings", bindings)

    @property
    def plan_sha256(self) -> str:
        return canonical_sha256(self.to_dict())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "candidate_id": self.candidate_id,
            "specification_sha256": self.specification_sha256,
            "identity_sha256": self.identity_sha256,
            "identity": thaw_json(self.identity),
            "family_id": self.family_id,
            "niche_id": self.niche_id,
            "design_profile_id": self.design_profile_id,
            "design_profile_sha256": self.design_profile_sha256,
            "registry_sha256s": thaw_json(self.registry_sha256s),
            "scoring_policy_id": self.scoring_policy_id,
            "palette": list(self.palette),
            "adapter_ids": list(self.adapter_ids),
            "pages": [item.to_dict() for item in self.pages],
            "asset_bindings": [item.to_dict() for item in self.asset_bindings],
            "score_basis_points": self.score_basis_points,
        }


ResolvedDesignPlan = CandidateDesignPlan


@dataclass(frozen=True)
class SampleEvaluation:
    results: Tuple[QAResult, ...]
    artifact_refs: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        results = tuple(self.results)
        if not results or any(not isinstance(item, QAResult) for item in results):
            raise TypeError("Sample evaluations require QAResult values.")
        object.__setattr__(self, "results", results)
        object.__setattr__(
            self,
            "artifact_refs",
            tuple(sorted(_tuple(self.artifact_refs, "artifact_refs", allow_empty=True))),
        )


@dataclass(frozen=True)
class CandidateAttempt:
    candidate_id: str
    decision: str
    reasons: Tuple[str, ...]
    artifact_refs: Tuple[str, ...]

    def __post_init__(self) -> None:
        if self.decision not in {"PASS", "REVISE", "ESCALATE", "BLOCK"}:
            raise ValueError("Candidate attempt has an unknown decision.")
        object.__setattr__(self, "reasons", tuple(self.reasons))
        object.__setattr__(self, "artifact_refs", tuple(sorted(self.artifact_refs)))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "decision": self.decision,
            "reasons": list(self.reasons),
            "artifact_refs": list(self.artifact_refs),
        }


@dataclass(frozen=True)
class SelectionReport:
    specification_sha256: str
    identity_sha256: str
    selected_candidate_id: str
    selected_plan_sha256: str
    attempts: Tuple[CandidateAttempt, ...]
    rejected_facts: Tuple[str, ...] = ()
    schema_version: str = SELECTION_REPORT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != SELECTION_REPORT_SCHEMA_VERSION:
            raise ValueError("Unsupported selection report schema_version.")
        attempts = tuple(self.attempts)
        if not attempts or attempts[-1].decision != "PASS":
            raise ValueError("Selection reports must end with a passing candidate.")
        object.__setattr__(self, "attempts", attempts)
        object.__setattr__(self, "rejected_facts", tuple(sorted(set(self.rejected_facts))))

    @property
    def report_sha256(self) -> str:
        return canonical_sha256(self.to_dict())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "specification_sha256": self.specification_sha256,
            "identity_sha256": self.identity_sha256,
            "selected_candidate_id": self.selected_candidate_id,
            "selected_plan_sha256": self.selected_plan_sha256,
            "attempts": [item.to_dict() for item in self.attempts],
            "rejected_facts": list(self.rejected_facts),
        }


@dataclass(frozen=True)
class PageCompatibilityRecord:
    page_id: str
    page_role: str
    template_id: str
    adapter_ids: Tuple[str, ...]
    semantic_fingerprint: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "page_id": self.page_id,
            "page_role": self.page_role,
            "template_id": self.template_id,
            "adapter_ids": list(self.adapter_ids),
            "semantic_fingerprint": self.semantic_fingerprint,
        }


@dataclass(frozen=True)
class CompatibilityReport:
    specification_sha256: str
    candidate_id: str
    family_id: str
    niche_id: str
    design_profile_id: str
    reference_registry_sha256: str
    hard_gates_passed: bool
    pages: Tuple[PageCompatibilityRecord, ...]
    rejected_facts: Tuple[str, ...] = ()
    schema_version: str = "1.0"

    def __post_init__(self) -> None:
        if self.schema_version != "1.0":
            raise ValueError("Unsupported compatibility report schema_version.")
        if self.hard_gates_passed is not True:
            raise ValueError("Selected compatibility reports require passing hard gates.")
        pages = tuple(self.pages)
        if not pages:
            raise ValueError("Compatibility reports require selected pages.")
        object.__setattr__(self, "pages", pages)
        object.__setattr__(self, "rejected_facts", tuple(sorted(set(self.rejected_facts))))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "specification_sha256": self.specification_sha256,
            "candidate_id": self.candidate_id,
            "family_id": self.family_id,
            "niche_id": self.niche_id,
            "design_profile_id": self.design_profile_id,
            "reference_registry_sha256": self.reference_registry_sha256,
            "hard_gates_passed": self.hard_gates_passed,
            "pages": [item.to_dict() for item in self.pages],
            "rejected_facts": list(self.rejected_facts),
        }


@dataclass(frozen=True)
class ProductDesignResolution:
    plan: ResolvedDesignPlan
    report: SelectionReport
    compatibility_report: CompatibilityReport

    def __post_init__(self) -> None:
        if self.plan.candidate_id != self.report.selected_candidate_id:
            raise ValueError("Selected plan and report candidate IDs must match.")
        if self.plan.plan_sha256 != self.report.selected_plan_sha256:
            raise ValueError("Selected plan and report hashes must match.")
        if self.compatibility_report.candidate_id != self.plan.candidate_id:
            raise ValueError("Compatibility report candidate must match the selected plan.")
        if self.compatibility_report.specification_sha256 != self.plan.specification_sha256:
            raise ValueError("Compatibility report specification hash must match the plan.")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "plan": self.plan.to_dict(),
            "compatibility_report": self.compatibility_report.to_dict(),
            "report": self.report.to_dict(),
        }


__all__ = (
    "CandidateAttempt",
    "CandidateDesignPlan",
    "CompatibilityReport",
    "PageCompatibilityRecord",
    "ProductDesignResolution",
    "ResolvedAssetBinding",
    "ResolvedDesignPlan",
    "ResolvedPageDesign",
    "ResolvedRegion",
    "ResolvedScoreComponent",
    "SampleEvaluation",
    "SelectionReport",
)
