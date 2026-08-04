"""Deterministic cross-domain selection with hard gates and visual-QA fallback."""

from __future__ import annotations

import itertools
from pathlib import Path
from typing import Callable, Mapping, Optional, Sequence, Tuple

from planner_generator.artifacts.hashing import canonical_sha256
from planner_generator.assets.models import UsageScope
from planner_generator.assets.policy import AssetGateError
from planner_generator.assets.registry import AssetRegistry
from planner_generator.content_profiles.registry import ContentProfileRegistry
from planner_generator.content_profiles.resolution import resolve_content_profile
from planner_generator.creative_system.design_profiles import (
    DesignProfile,
    DesignProfileRegistry,
)
from planner_generator.creative_system.brand_policy import BrandPolicy
from planner_generator.format_adapters.base import (
    FormatAdapter,
    FormatAdapterRegistry,
    SemanticPage,
)
from planner_generator.product_families.models import NavigationExpectation
from planner_generator.product_families.registry import ProductFamilyRegistry
from planner_generator.product_specification.models import CanonicalPage, ProductSpecification
from planner_generator.quality.models import RevisionDecision, decide_revision
from planner_generator.reference_corpus.pattern_index import ReferencePatternIndex
from planner_generator.templates.compatibility import evaluate_compatibility
from planner_generator.templates.ranking import RankedTemplate, RankingContext, rank_templates
from planner_generator.templates.registry import TemplateRegistry

from .models import (
    CandidateAttempt,
    CandidateDesignPlan,
    CompatibilityReport,
    PageCompatibilityRecord,
    ProductDesignResolution,
    ResolvedAdaptation,
    ResolvedAssetBinding,
    ResolvedPageDesign,
    ResolvedRegion,
    ResolvedScoreComponent,
    SampleEvaluation,
    SelectionReport,
)


MAX_CANDIDATES = 64
MAX_SELECTED_ASSETS = 8
MAX_SELECTED_ASSET_BYTES = 2 * 1024 * 1024
SampleEvaluator = Callable[[CandidateDesignPlan], SampleEvaluation]
ResolvedCanonicalPage = Tuple[CanonicalPage, str, Mapping[str, object], str]


class SampleRenderInfrastructureError(RuntimeError):
    """A run-global renderer failure that must not be treated as candidate fallback."""


class NoPassingDesignCandidateError(RuntimeError):
    """All compatible candidates failed candidate-local sample QA."""


def resolve_product_design(
    specification: ProductSpecification,
    *,
    family_registry: ProductFamilyRegistry,
    content_registry: ContentProfileRegistry,
    design_registry: DesignProfileRegistry,
    brand_policy: BrandPolicy,
    template_registry: TemplateRegistry,
    adapter_registry: FormatAdapterRegistry,
    asset_registry: AssetRegistry,
    asset_root: Path,
    reference_pattern_index: ReferencePatternIndex,
    sample_evaluator: SampleEvaluator,
) -> ProductDesignResolution:
    """Resolve and select the highest-ranked candidate that passes sample QA."""

    if not isinstance(specification, ProductSpecification):
        raise TypeError("specification must be a ProductSpecification.")
    intent = specification.design_intent
    if intent is None:
        raise ValueError("Phase 3 design resolution requires design_intent.")
    _validate_brand_identity(specification, brand_policy)
    family = family_registry.require(intent.product_family_id)
    _validate_navigation_contract(specification, family.navigation_expectation)
    content_profile = content_registry.require(intent.niche_profile_id)
    requirements = resolve_content_profile(family, content_profile)
    _validate_reference_patterns(
        requirements.reference_patterns,
        content_profile.niche_id,
        reference_pattern_index,
    )
    pages = _canonical_pages(specification)
    _require_page_roles(requirements.required_page_roles, pages)
    _validate_variant_rules(family.variant_rules, pages)
    _require_family_formats(family.supported_format_ids, intent.format_adapter_ids)
    adapters = tuple(adapter_registry.require(item) for item in intent.format_adapter_ids)
    profiles = _selected_profiles(intent.preferred_design_profile_ids, design_registry)
    registry_sha256s = {
        "asset_registry": canonical_sha256(asset_registry.to_dict()),
        "brand_policy": canonical_sha256(brand_policy.to_dict()),
        "content_profiles": canonical_sha256(
            [item.to_dict() for item in content_registry.profiles]
        ),
        "design_profiles": canonical_sha256(
            [item.to_dict() for item in design_registry.profiles]
        ),
        "format_adapters": canonical_sha256(
            [item.to_dict() for item in adapter_registry.adapters]
        ),
        "product_families": canonical_sha256(
            [item.to_dict() for item in family_registry.families]
        ),
        "reference_pattern_index": canonical_sha256(
            reference_pattern_index.to_dict()
        ),
        "reference_registry": reference_pattern_index.reference_registry_sha256,
        "templates": template_registry.sha256,
    }

    candidates = []
    rejected_facts = []
    last_asset_error: Optional[AssetGateError] = None
    for design_profile in profiles:
        if content_profile.niche_id not in design_profile.buyer_fit.niches:
            rejected_facts.append(
                "Design profile '{}' does not support niche '{}'.".format(
                    design_profile.design_profile_id, content_profile.niche_id
                )
            )
            continue
        try:
            bindings = _asset_bindings(
                design_profile,
                asset_registry,
                Path(asset_root),
            )
        except AssetGateError as error:
            last_asset_error = error
            rejected_facts.append(str(error))
            continue
        profile_candidates, profile_rejections = _build_profile_candidates(
            specification=specification,
            pages=pages,
            family_id=family.family_id,
            niche_id=content_profile.niche_id,
            design_profile=design_profile,
            template_registry=template_registry,
            adapter_ids=intent.format_adapter_ids,
            adapters=adapters,
            available_asset_ids=tuple(item.asset_id for item in bindings),
            reference_patterns=requirements.reference_patterns,
            autonomous=intent.autonomous,
            asset_bindings=bindings,
            navigation_required=(
                family.navigation_expectation is NavigationExpectation.REQUIRED
            ),
            registry_sha256s=registry_sha256s,
        )
        candidates.extend(profile_candidates)
        rejected_facts.extend(profile_rejections)
    if not candidates:
        if last_asset_error is not None and len(profiles) == 1:
            raise last_asset_error
        raise ValueError(
            "No compatible design candidates. {}".format(" ".join(sorted(rejected_facts)))
        )
    ranked_candidates = tuple(
        sorted(
            candidates,
            key=lambda item: (-item.score_basis_points, item.candidate_id),
        )[:MAX_CANDIDATES]
    )
    attempts = []
    for candidate in ranked_candidates:
        evaluation = sample_evaluator(candidate)
        if not isinstance(evaluation, SampleEvaluation):
            raise TypeError("sample_evaluator must return SampleEvaluation.")
        decision = decide_revision(evaluation.results)
        attempts.append(
            CandidateAttempt(
                candidate_id=candidate.candidate_id,
                decision=decision.value,
                reasons=tuple(
                    result.message for result in evaluation.results if not result.passed
                ),
                artifact_refs=evaluation.artifact_refs,
            )
        )
        if decision is RevisionDecision.PASS:
            report = SelectionReport(
                specification_sha256=candidate.specification_sha256,
                identity_sha256=candidate.identity_sha256,
                selected_candidate_id=candidate.candidate_id,
                selected_plan_sha256=candidate.plan_sha256,
                attempts=tuple(attempts),
                rejected_facts=tuple(rejected_facts),
            )
            compatibility_report = CompatibilityReport(
                specification_sha256=candidate.specification_sha256,
                candidate_id=candidate.candidate_id,
                family_id=candidate.family_id,
                niche_id=candidate.niche_id,
                design_profile_id=candidate.design_profile_id,
                reference_registry_sha256=candidate.registry_sha256s[
                    "reference_registry"
                ],
                hard_gates_passed=True,
                pages=tuple(
                    PageCompatibilityRecord(
                        page_id=page.page_id,
                        page_role=page.page_role,
                        template_id=page.template_id,
                        adapter_ids=page.adapter_ids,
                        semantic_fingerprint=page.semantic_fingerprint,
                    )
                    for page in candidate.pages
                ),
                rejected_facts=tuple(rejected_facts),
            )
            return ProductDesignResolution(candidate, report, compatibility_report)
    raise NoPassingDesignCandidateError(
        "All {} compatible design candidates failed sample QA.".format(len(attempts))
    )


def _canonical_pages(
    specification: ProductSpecification,
) -> Tuple[ResolvedCanonicalPage, ...]:
    pages = []
    for entry in specification.inventory:
        page = entry.page
        role = page.metadata.get("page_role")
        content = page.metadata.get("content")
        if not isinstance(role, str) or not role:
            raise ValueError("Every Phase 3 canonical page requires metadata.page_role.")
        if not isinstance(content, Mapping) or not content:
            raise ValueError(
                "Canonical page '{}' requires non-empty metadata.content.".format(page.page_id)
            )
        for repeat_index in range(1, entry.repeat + 1):
            resolved_page_id = (
                page.page_id
                if entry.repeat == 1
                else "{}-{:03d}".format(page.page_id, repeat_index)
            )
            pages.append((page, role, content, resolved_page_id))
    page_ids = tuple(item[3] for item in pages)
    if len(page_ids) != len(set(page_ids)):
        raise ValueError("Expanded Phase 3 page IDs must be unique.")
    return tuple(pages)


def _require_page_roles(
    required_roles: Sequence[str], pages: Sequence[ResolvedCanonicalPage]
) -> None:
    available = {role for _, role, _, _ in pages}
    missing = tuple(role for role in required_roles if role not in available)
    if missing:
        raise ValueError("Missing required page role(s): {}.".format(", ".join(missing)))


def _validate_variant_rules(
    rule_ids: Sequence[str],
    pages: Sequence[ResolvedCanonicalPage],
) -> None:
    by_role = {}
    for _, role, content, _ in pages:
        by_role.setdefault(role, []).append(content)
    supported = {
        "dated_year_required",
        "monday_or_sunday_start",
        "navigation_targets_must_resolve",
        "exercise_sequence_preserved",
        "response_space_required",
        "action_plan_concludes_sequence",
        "tracking_interval_declared",
        "completion_state_visible",
        "bundle_sections_identifiable",
    }
    unknown = sorted(set(rule_ids).difference(supported))
    if unknown:
        raise ValueError("Unsupported product-family variant rule(s): {}.".format(", ".join(unknown)))
    if "dated_year_required" in rule_ids and not any(
        content.get("year") for content in by_role.get("monthly_calendar", ())
    ):
        raise ValueError("dated_year_required needs monthly_calendar content.year.")
    if "monday_or_sunday_start" in rule_ids and any(
        content.get("week_start") not in {"monday", "sunday"}
        for content in by_role.get("weekly_schedule", ())
    ):
        raise ValueError("monday_or_sunday_start requires week_start monday or sunday.")
    role_order = [role for _, role, _, _ in pages]
    if "exercise_sequence_preserved" in rule_ids:
        if role_order.index("workbook_index") > role_order.index("guided_exercise"):
            raise ValueError("exercise_sequence_preserved requires the workbook index first.")
    if "response_space_required" in rule_ids and any(
        not content.get("response_fields")
        for content in by_role.get("guided_exercise", ())
    ):
        raise ValueError("response_space_required needs guided response_fields.")
    if "action_plan_concludes_sequence" in rule_ids:
        if role_order.index("action_plan") < max(
            index for index, role in enumerate(role_order) if role == "guided_exercise"
        ):
            raise ValueError("action_plan_concludes_sequence requires the action plan last.")
    if "tracking_interval_declared" in rule_ids and any(
        not content.get("tracking_period")
        for content in by_role.get("tracker", ())
    ):
        raise ValueError("tracking_interval_declared needs tracker tracking_period.")
    if "completion_state_visible" in rule_ids:
        completion_values = tuple(
            content.get("completion_marks") or content.get("status_entries")
            for role in ("checklist", "tracker")
            for content in by_role.get(role, ())
        )
        if not completion_values or any(not value for value in completion_values):
            raise ValueError("completion_state_visible needs completion or status fields.")
    if "bundle_sections_identifiable" in rule_ids and any(
        not content.get("category_labels") or not content.get("included_page_labels")
        for content in by_role.get("bundle_index", ())
    ):
        raise ValueError("bundle_sections_identifiable needs category and included-page labels.")


def _validate_brand_identity(
    specification: ProductSpecification, policy: BrandPolicy
) -> None:
    if not isinstance(policy, BrandPolicy):
        raise TypeError("brand_policy must be a BrandPolicy.")
    identity = specification.identity
    if policy.require_identity_match and identity.brand_name != policy.brand_name:
        raise ValueError(
            "Product parent brand must be '{}'.".format(policy.brand_name)
        )
    word_count = len(identity.product_name.split())
    if word_count > policy.max_customer_title_words:
        raise ValueError(
            "Product title exceeds the parent-brand {} word limit.".format(
                policy.max_customer_title_words
            )
        )


def _require_family_formats(
    supported: Sequence[str], adapter_ids: Sequence[str]
) -> None:
    requested = {_base_adapter_id(item) for item in adapter_ids}
    missing = sorted(requested.difference(supported))
    if missing:
        raise ValueError("Product family does not support format(s): {}.".format(", ".join(missing)))


def _validate_navigation_contract(
    specification: ProductSpecification,
    expectation: NavigationExpectation,
) -> None:
    if expectation is not NavigationExpectation.REQUIRED:
        return
    if not {"internal_navigation", "hyperlinked_pdf"}.intersection(
        specification.capabilities
    ):
        raise ValueError(
            "Navigable product families require a canonical navigation capability."
        )
    if not specification.navigation:
        raise ValueError(
            "Navigable product families require at least one canonical navigation link."
        )


def _validate_reference_patterns(
    pattern_ids: Sequence[str], niche_id: str, index: ReferencePatternIndex
) -> None:
    unknown = sorted(set(pattern_ids).difference(index.pattern_ids))
    if unknown:
        raise ValueError(
            "Content profile uses unknown reference pattern(s): {}.".format(
                ", ".join(unknown)
            )
        )
    patterns = {item.pattern_id: item for item in index.patterns}
    mismatched = tuple(
        pattern_id
        for pattern_id in pattern_ids
        if niche_id not in patterns[pattern_id].niches
    )
    if mismatched:
        raise ValueError(
            "Reference pattern niche mismatch: {}.".format(", ".join(mismatched))
        )


def _base_adapter_id(adapter_id: str) -> str:
    head, marker, suffix = adapter_id.rpartition(".v")
    return head if marker and suffix.isdigit() else adapter_id


def _selected_profiles(
    preferred_ids: Sequence[str], registry: DesignProfileRegistry
) -> Tuple[DesignProfile, ...]:
    if preferred_ids:
        return tuple(registry.require(item) for item in preferred_ids)
    return registry.profiles


def _asset_bindings(
    profile: DesignProfile, registry: AssetRegistry, asset_root: Path
) -> Tuple[ResolvedAssetBinding, ...]:
    if len(profile.referenced_asset_ids) > MAX_SELECTED_ASSETS:
        raise AssetGateError(
            "Design profile exceeds the {} selected-asset limit.".format(
                MAX_SELECTED_ASSETS
            )
        )
    bindings = []
    aggregate_bytes = 0
    for asset_id in profile.referenced_asset_ids:
        record, content = registry.require_approved_bytes(
            asset_id,
            UsageScope.PRODUCT_EMBEDDED,
            asset_root=asset_root,
        )
        aggregate_bytes += len(content)
        if aggregate_bytes > MAX_SELECTED_ASSET_BYTES:
            raise AssetGateError(
                "Design profile exceeds the {}-byte selected-asset limit.".format(
                    MAX_SELECTED_ASSET_BYTES
                )
            )
        evidence = record.license_evidence
        if evidence is None:
            raise AssetGateError("Asset '{}' has no license evidence.".format(asset_id))
        bindings.append(
            ResolvedAssetBinding(
                asset_id=asset_id,
                content_sha256=record.content_sha256,
                license_evidence_sha256=evidence.evidence_sha256,
                relative_path=record.relative_path,
                usage_scope=UsageScope.PRODUCT_EMBEDDED.value,
                attribution_required=evidence.attribution_required,
                attribution_text=evidence.attribution_text,
            )
        )
    return tuple(bindings)


def _build_profile_candidates(
    *,
    specification: ProductSpecification,
    pages: Sequence[ResolvedCanonicalPage],
    family_id: str,
    niche_id: str,
    design_profile: DesignProfile,
    template_registry: TemplateRegistry,
    adapter_ids: Tuple[str, ...],
    adapters: Sequence[FormatAdapter],
    available_asset_ids: Tuple[str, ...],
    reference_patterns: Tuple[str, ...],
    autonomous: bool,
    asset_bindings: Tuple[ResolvedAssetBinding, ...],
    navigation_required: bool,
    registry_sha256s: Mapping[str, str],
) -> Tuple[Tuple[CandidateDesignPlan, ...], Tuple[str, ...]]:
    ranked_by_page = []
    rejected = []
    required_formats = tuple(_base_adapter_id(item) for item in adapter_ids)
    for page, role, content, resolved_page_id in pages:
        context = RankingContext(
            product_family_id=family_id,
            niche_id=niche_id,
            page_role=role,
            required_format_ids=required_formats,
            design_profile_id=design_profile.design_profile_id,
            available_asset_ids=available_asset_ids,
            available_reference_patterns=reference_patterns,
            compatible_template_families=design_profile.compatible_template_families,
            autonomous=autonomous,
        )
        request = context.compatibility_request()
        for manifest in template_registry.for_page_role(role):
            result = evaluate_compatibility(manifest, request)
            if not result.compatible:
                rejected.append(
                    "Page '{}' rejected template '{}': {}".format(
                        resolved_page_id,
                        manifest.template_id,
                        " | ".join(result.reasons),
                    )
                )
        ranked = rank_templates(template_registry, context)
        for item in ranked:
            missing_fields = sorted(
                set(item.manifest.required_content_fields).difference(content)
            )
            if missing_fields:
                rejected.append(
                    "Page '{}' rejected template '{}': missing canonical content field(s) {}.".format(
                        resolved_page_id,
                        item.template_id,
                        ", ".join(missing_fields),
                    )
                )
        content_compatible = tuple(
            item
            for item in ranked
            if not set(item.manifest.required_content_fields).difference(content)
        )
        if not content_compatible:
            rejected.append(
                "No compatible template for page role '{}' and supplied content fields.".format(role)
            )
            return (), tuple(rejected)
        ranked_by_page.append(content_compatible)
    combinations = itertools.product(*ranked_by_page)
    candidates = []
    for selected in itertools.islice(combinations, MAX_CANDIDATES):
        candidate = _candidate(
            specification,
            pages,
            family_id,
            niche_id,
            design_profile,
            adapter_ids,
            adapters,
            tuple(selected),
            asset_bindings,
            navigation_required,
            registry_sha256s,
        )
        candidates.append(candidate)
    return tuple(candidates), tuple(rejected)


def _candidate(
    specification: ProductSpecification,
    pages: Sequence[ResolvedCanonicalPage],
    family_id: str,
    niche_id: str,
    design_profile: DesignProfile,
    adapter_ids: Tuple[str, ...],
    adapters: Sequence[FormatAdapter],
    selected: Tuple[RankedTemplate, ...],
    asset_bindings: Tuple[ResolvedAssetBinding, ...],
    navigation_required: bool,
    registry_sha256s: Mapping[str, str],
) -> CandidateDesignPlan:
    choice = {
        "specification_sha256": canonical_sha256(specification.to_dict()),
        "design_profile_id": design_profile.design_profile_id,
        "adapter_ids": list(adapter_ids),
        "templates": [item.template_id for item in selected],
    }
    candidate_id = "candidate-{}".format(canonical_sha256(choice)[:16])
    resolved_pages = []
    for (page, role, content, resolved_page_id), ranked in zip(pages, selected):
        semantic_page = SemanticPage(
            page_role=role,
            semantic_purpose=page.title,
            core_content=content,
            required_sections=tuple(sorted(content)),
            verified_capabilities=specification.capabilities,
            navigation_required=navigation_required,
            decorations=tuple(binding.asset_id for binding in asset_bindings),
        )
        adapted = tuple(adapter.adapt(semantic_page) for adapter in adapters)
        if any(item.semantic_fingerprint != semantic_page.semantic_fingerprint for item in adapted):
            raise ValueError("Format adaptation changed canonical semantic content.")
        manifest = ranked.manifest
        bound_asset_ids = {item.asset_id for item in asset_bindings}
        missing_bound_assets = sorted(
            set(manifest.required_asset_ids).difference(bound_asset_ids)
        )
        if missing_bound_assets:
            raise ValueError(
                "Template '{}' requires asset(s) outside design profile '{}': {}.".format(
                    manifest.template_id,
                    design_profile.design_profile_id,
                    ", ".join(missing_bound_assets),
                )
            )
        resolved_pages.append(
            ResolvedPageDesign(
                page_id=resolved_page_id,
                page_role=role,
                title=page.title,
                content=content,
                template_id=manifest.template_id,
                composition_variant=manifest.composition_variant,
                semantic_fingerprint=semantic_page.semantic_fingerprint,
                adapter_ids=adapter_ids,
                score_basis_points=ranked.total_score,
                score_components=tuple(
                    ResolvedScoreComponent(item.name, item.points, item.rationale)
                    for item in ranked.score_components
                ),
                density_range=manifest.density_range,
                navigation_required=navigation_required,
                qa_policy_id=manifest.qa_policy_id,
                known_failure_conditions=manifest.known_failure_conditions,
                required_asset_ids=manifest.required_asset_ids,
                regions=tuple(
                    ResolvedRegion(
                        item.region_id,
                        item.semantic_role,
                        item.bounds,
                        item.required_content_fields + item.optional_content_fields,
                    )
                    for item in manifest.layout_regions
                ),
                adaptations=tuple(
                    ResolvedAdaptation(
                        adapter_id=item.adapter_id,
                        semantic_fingerprint=item.semantic_fingerprint,
                        width=item.dimensions.width,
                        height=item.dimensions.height,
                        unit=item.dimensions.unit,
                        margins=(
                            item.margins.top,
                            item.margins.right,
                            item.margins.bottom,
                            item.margins.left,
                        ),
                        grid_scale=item.grid_scale,
                        writing_area_scale=item.writing_area_scale,
                        text_scale=item.text_scale,
                        header_footer_treatment=item.header_footer_treatment,
                        tab_placement=item.tab_placement,
                        navigation_visible=item.navigation_visible,
                        print_safe_colors=item.print_safe_colors,
                        annotation_spacing=item.annotation_spacing,
                        decorations=item.decorations,
                    )
                    for item in adapted
                ),
            )
        )
    palette = (
        design_profile.palette.primary
        + design_profile.palette.secondary
        + design_profile.palette.accents
        + design_profile.palette.neutrals
    )
    identity = specification.identity.to_dict()
    return CandidateDesignPlan(
        candidate_id=candidate_id,
        specification_sha256=canonical_sha256(specification.to_dict()),
        identity_sha256=canonical_sha256(identity),
        identity=identity,
        family_id=family_id,
        niche_id=niche_id,
        design_profile_id=design_profile.design_profile_id,
        design_profile_sha256=canonical_sha256(design_profile.to_dict()),
        registry_sha256s=registry_sha256s,
        scoring_policy_id=selected[0].ranking_policy_id,
        palette=palette,
        adapter_ids=adapter_ids,
        pages=tuple(resolved_pages),
        asset_bindings=asset_bindings,
        score_basis_points=sum(item.score_basis_points for item in resolved_pages),
    )


__all__ = (
    "NoPassingDesignCandidateError",
    "SampleRenderInfrastructureError",
    "resolve_product_design",
)
