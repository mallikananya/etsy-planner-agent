"""Pure compatibility checks between resolved intent and page manifests."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence, Tuple

from .models import TemplateManifest, TemplateMaturity, _identifier_tuple


_TEMPLATE_FAMILY_BY_PAGE_ROLE = {
    "cover": "covers",
    "index": "indexes",
    "academic_year_overview": "yearly",
    "semester_overview": "yearly",
    "monthly_calendar": "monthly",
    "weekly_schedule": "weekly",
    "assignment_tracker": "trackers",
    "bundle_index": "dashboards",
    "home_dashboard": "dashboards",
    "tracker": "trackers",
    "cleaning_tracker": "trackers",
    "maintenance_log": "trackers",
    "checklist": "checklists",
    "household_checklist": "checklists",
    "workbook_index": "dashboards",
    "guided_exercise": "worksheets",
    "brand_foundations_exercise": "worksheets",
    "audience_profile": "worksheets",
    "brand_voice_exercise": "worksheets",
    "visual_direction_checklist": "checklists",
    "action_plan": "schedules",
}


@dataclass(frozen=True)
class CompatibilityRequest:
    product_family_id: str
    niche_id: str
    page_role: str
    required_format_ids: Tuple[str, ...]
    design_profile_id: str
    available_asset_ids: Tuple[str, ...] = ()
    available_reference_patterns: Tuple[str, ...] = ()
    compatible_template_families: Tuple[str, ...] = ()
    autonomous: bool = False

    def __post_init__(self) -> None:
        for field_name in (
            "product_family_id",
            "niche_id",
            "page_role",
            "design_profile_id",
        ):
            object.__setattr__(
                self,
                field_name,
                _identifier_tuple((getattr(self, field_name),), field_name)[0],
            )
        for field_name, allow_empty in (
            ("required_format_ids", False),
            ("available_asset_ids", True),
            ("available_reference_patterns", True),
            ("compatible_template_families", True),
        ):
            object.__setattr__(
                self,
                field_name,
                _identifier_tuple(
                    getattr(self, field_name), field_name, allow_empty=allow_empty
                ),
            )
        if not isinstance(self.autonomous, bool):
            raise TypeError("autonomous must be a boolean.")


@dataclass(frozen=True)
class CompatibilityResult:
    template_id: str
    compatible: bool
    reasons: Tuple[str, ...]
    matched_dimensions: Tuple[str, ...]


def evaluate_compatibility(
    manifest: TemplateManifest, request: CompatibilityRequest
) -> CompatibilityResult:
    if not isinstance(manifest, TemplateManifest):
        raise TypeError("manifest must be a TemplateManifest.")
    if not isinstance(request, CompatibilityRequest):
        raise TypeError("request must be a CompatibilityRequest.")

    reasons = []
    matched = []
    _match_value(
        request.product_family_id,
        manifest.supported_product_families,
        "product family",
        "family",
        reasons,
        matched,
    )
    template_family = _TEMPLATE_FAMILY_BY_PAGE_ROLE.get(manifest.page_role)
    if not request.compatible_template_families:
        matched.append("template_family")
    elif template_family is None:
        reasons.append(
            "Template page role '{}' has no registered template family.".format(
                manifest.page_role
            )
        )
    elif template_family not in request.compatible_template_families:
        reasons.append(
            "Design profile does not permit template family '{}'.".format(
                template_family
            )
        )
    else:
        matched.append("template_family")
    _match_value(
        request.niche_id,
        manifest.supported_niches,
        "niche",
        "niche",
        reasons,
        matched,
    )
    if request.page_role == manifest.page_role:
        matched.append("page_role")
    else:
        reasons.append(
            "Template page role '{}' does not match required page role '{}'.".format(
                manifest.page_role, request.page_role
            )
        )
    missing_formats = set(request.required_format_ids) - set(
        manifest.supported_formats
    )
    if missing_formats:
        reasons.append(
            "Template does not support required format(s): {}.".format(
                ", ".join(sorted(missing_formats))
            )
        )
    else:
        matched.append("all_required_formats")
    _match_value(
        request.design_profile_id,
        manifest.compatible_design_profiles,
        "design profile",
        "design_profile",
        reasons,
        matched,
    )

    missing_assets = set(manifest.required_asset_ids) - set(
        request.available_asset_ids
    )
    if missing_assets:
        reasons.append(
            "Template lacks approved asset availability for: {}.".format(
                ", ".join(sorted(missing_assets))
            )
        )
    else:
        matched.append("assets")
    missing_patterns = set(manifest.validated_reference_patterns) - set(
        request.available_reference_patterns
    )
    if missing_patterns:
        reasons.append(
            "Template lacks available reference pattern(s): {}.".format(
                ", ".join(sorted(missing_patterns))
            )
        )
    else:
        matched.append("reference_patterns")

    if manifest.maturity is TemplateMaturity.DEPRECATED:
        reasons.append("Deprecated templates cannot be selected for new products.")
    elif request.autonomous and not manifest.maturity.autonomous_eligible:
        reasons.append(
            "Autonomous selection requires production template maturity."
        )
    else:
        matched.append("maturity")
    return CompatibilityResult(
        template_id=manifest.template_id,
        compatible=not reasons,
        reasons=tuple(sorted(reasons)),
        matched_dimensions=tuple(sorted(matched)),
    )


def _match_value(
    value: str,
    supported: Sequence[str],
    label: str,
    dimension: str,
    reasons: list[str],
    matched: list[str],
) -> None:
    if value in supported:
        matched.append(dimension)
    else:
        reasons.append(
            "Template does not support {} '{}'.".format(label, value)
        )


__all__ = (
    "CompatibilityRequest",
    "CompatibilityResult",
    "evaluate_compatibility",
)
