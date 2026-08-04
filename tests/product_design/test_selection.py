from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from planner_generator.assets.policy import AssetGateError
from planner_generator.assets.registry import AssetRegistry, load_asset_registry
from planner_generator.content_profiles.registry import load_content_profile_registry
from planner_generator.creative_system.design_profiles import load_design_profile_registry
from planner_generator.creative_system.design_profiles import DesignProfileRegistry
from planner_generator.creative_system.brand_policy import BrandPolicy
from planner_generator.format_adapters.base import load_format_adapter_registry
from planner_generator.product_design.models import SampleEvaluation
from planner_generator.product_design.selection import (
    SampleRenderInfrastructureError,
    resolve_product_design,
)
from planner_generator.product_families.registry import load_product_family_registry
from planner_generator.quality.models import QAResult, Severity
from planner_generator.reference_corpus.pattern_index import load_reference_pattern_index
from planner_generator.reference_corpus.registry import load_reference_registry
from planner_generator.templates.registry import load_template_registry
from planner_generator.templates.registry import TemplateRegistry

from .helpers import FAMILY_CASES, ROOT, build_specification


ASSET_ROOT = ROOT / "assets" / "approved"


def _registries(asset_registry: AssetRegistry | None = None) -> dict[str, object]:
    reference_registry = load_reference_registry(
        ROOT / "specs" / "references" / "reference_registry.json"
    )
    return {
        "family_registry": load_product_family_registry(ROOT / "specs" / "product_families"),
        "content_registry": load_content_profile_registry(ROOT / "specs" / "content_profiles"),
        "design_registry": load_design_profile_registry(ROOT / "creative_profiles"),
        "brand_policy": BrandPolicy.load(
            ROOT / "creative_profiles" / "atelier_aurelia.v1.brand-policy.json"
        ),
        "template_registry": load_template_registry(ROOT / "templates"),
        "adapter_registry": load_format_adapter_registry(ROOT / "specs" / "format_adapters"),
        "asset_registry": asset_registry or load_asset_registry(ROOT / "specs" / "assets" / "registry.json"),
        "asset_root": ASSET_ROOT,
        "reference_pattern_index": load_reference_pattern_index(
            ROOT / "specs" / "references" / "pattern_index.json",
            reference_registry,
        ),
    }


def _passing_evaluator(_candidate: object) -> SampleEvaluation:
    return SampleEvaluation(
        results=(
            QAResult(
                policy_id="tests.explicit_sample_evaluator",
                passed=True,
                severity=Severity.HARD,
                score=1.0,
                message="Explicit test sample evaluation passed.",
            ),
        )
    )


def _resolve_design(
    specification: object,
    *,
    sample_evaluator=None,
    **kwargs: object,
):
    return resolve_product_design(
        specification,
        sample_evaluator=sample_evaluator or _passing_evaluator,
        **kwargs,
    )


@pytest.mark.parametrize(("family_id", "niche_id", "profile_id"), FAMILY_CASES)
def test_three_families_resolve_all_roles_and_formats_deterministically(
    family_id: str, niche_id: str, profile_id: str
) -> None:
    specification = build_specification(family_id, niche_id, profile_id)

    first = _resolve_design(specification, **_registries())
    second = _resolve_design(specification, **_registries())

    assert first.to_dict() == second.to_dict()
    assert first.plan.plan_sha256 == second.plan.plan_sha256
    assert {page.page_role for page in first.plan.pages} == {
        item.page.metadata["page_role"] for item in specification.inventory
    }
    assert all(
        set(page.adapter_ids) == set(specification.design_intent.format_adapter_ids)
        for page in first.plan.pages
    )
    assert all(page.score_components for page in first.plan.pages)
    assert all(
        page.score_basis_points == sum(item.points for item in page.score_components)
        for page in first.plan.pages
    )
    assert first.report.attempts[-1].decision == "PASS"
    assert first.plan.scoring_policy_id == "template-ranking.v1"
    assert set(first.plan.registry_sha256s) == {
        "asset_registry",
        "brand_policy",
        "content_profiles",
        "design_profiles",
        "format_adapters",
        "product_families",
        "reference_pattern_index",
        "reference_registry",
        "templates",
    }
    assert first.compatibility_report.hard_gates_passed is True
    assert len(first.compatibility_report.pages) == len(first.plan.pages)


def test_design_resolution_requires_an_explicit_sample_evaluator() -> None:
    specification = build_specification(*FAMILY_CASES[0])

    with pytest.raises(TypeError, match="sample_evaluator"):
        resolve_product_design(specification, **_registries())


def test_different_families_select_meaningfully_different_compositions() -> None:
    resolved = tuple(
        _resolve_design(
            build_specification(family_id, niche_id, profile_id),
            **_registries(),
        )
        for family_id, niche_id, profile_id in FAMILY_CASES
    )

    template_sets = {
        tuple(page.template_id for page in result.plan.pages) for result in resolved
    }
    composition_sets = {
        tuple(page.composition_variant for page in result.plan.pages)
        for result in resolved
    }
    assert len(template_sets) == 3
    assert len(composition_sets) == 3


def test_repeated_page_roles_receive_stable_unique_design_page_ids() -> None:
    specification = build_specification(*FAMILY_CASES[2])
    repeated_first = replace(specification.inventory[0], repeat=2)
    repeated = replace(
        specification,
        declared_page_count=specification.declared_page_count + 1,
        inventory=(repeated_first,) + specification.inventory[1:],
    )

    result = _resolve_design(repeated, **_registries())

    assert len(result.plan.pages) == repeated.declared_page_count
    assert result.plan.pages[0].page_id.endswith("-001")
    assert result.plan.pages[1].page_id.endswith("-002")
    assert result.plan.pages[0].page_role == result.plan.pages[1].page_role == "cover"


def test_design_profile_cannot_change_product_identity_or_semantic_content() -> None:
    specification = build_specification(*FAMILY_CASES[0], product_name="Accepted Academic Planner")
    result = _resolve_design(specification, **_registries())

    assert result.plan.identity == specification.identity.to_dict()
    assert result.plan.identity_sha256 == result.report.identity_sha256
    assert tuple(page.page_id for page in result.plan.pages) == tuple(
        item.page.page_id for item in specification.inventory
    )
    assert all(page.semantic_fingerprint for page in result.plan.pages)


def test_parent_brand_policy_rejects_identity_drift_and_keyword_stuffed_titles() -> None:
    specification = build_specification(*FAMILY_CASES[0])
    wrong_brand = replace(
        specification,
        identity=replace(specification.identity, brand_name="Injected Brand"),
    )
    with pytest.raises(ValueError, match="parent brand|Atelier Aurelia"):
        _resolve_design(wrong_brand, **_registries())

    long_title = replace(
        specification,
        identity=replace(
            specification.identity,
            product_name="One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen",
        ),
    )
    with pytest.raises(ValueError, match="title|word"):
        _resolve_design(long_title, **_registries())


def test_navigable_family_requires_canonical_capability_and_link_evidence() -> None:
    specification = build_specification(*FAMILY_CASES[0])

    without_capability = replace(
        specification,
        capabilities=("pdf_export", "printable_pdf"),
        navigation=(),
    )
    with pytest.raises(ValueError, match="navigation capability"):
        _resolve_design(without_capability, **_registries())

    without_link = replace(specification, navigation=())
    with pytest.raises(ValueError, match="navigation link"):
        _resolve_design(without_link, **_registries())


def test_structural_family_variant_rules_are_enforced() -> None:
    specification = build_specification(*FAMILY_CASES[0])
    monthly_index = next(
        index
        for index, entry in enumerate(specification.inventory)
        if entry.page.metadata["page_role"] == "monthly_calendar"
    )
    entry = specification.inventory[monthly_index]
    content = dict(entry.page.metadata["content"])
    content.pop("year")
    invalid_entry = replace(
        entry,
        page=replace(
            entry.page,
            metadata={"page_role": "monthly_calendar", "content": content},
        ),
    )
    inventory = list(specification.inventory)
    inventory[monthly_index] = invalid_entry

    with pytest.raises(ValueError, match="dated_year_required"):
        _resolve_design(
            replace(specification, inventory=tuple(inventory)),
            **_registries(),
        )


def test_missing_required_roles_and_unsupported_family_niche_fail_before_sampling() -> None:
    incomplete = build_specification(
        *FAMILY_CASES[0],
        roles=("cover", "index", "monthly_calendar", "weekly_schedule"),
    )
    called = False

    def evaluator(_candidate: object) -> SampleEvaluation:
        nonlocal called
        called = True
        raise AssertionError("sample evaluator must not run")

    with pytest.raises(ValueError, match="required page role"):
        _resolve_design(incomplete, sample_evaluator=evaluator, **_registries())
    assert called is False

    mismatched = replace(
        build_specification(*FAMILY_CASES[0]).design_intent,
        niche_profile_id="home_management",
    )
    specification = replace(build_specification(*FAMILY_CASES[0]), design_intent=mismatched)
    with pytest.raises(ValueError, match="not compatible"):
        _resolve_design(specification, **_registries())


def test_unapproved_or_tampered_profile_asset_cannot_enter_a_design_plan(tmp_path: Path) -> None:
    specification = build_specification(*FAMILY_CASES[0])
    with pytest.raises(AssetGateError, match="not registered"):
        _resolve_design(
            specification,
            **_registries(asset_registry=AssetRegistry()),
        )

    tampered_root = tmp_path / "assets"
    source = ASSET_ROOT / "generated" / "asset.motif.academic-lines.v1.png"
    destination = tampered_root / "generated" / source.name
    destination.parent.mkdir(parents=True)
    destination.write_bytes(source.read_bytes() + b"tampered")
    kwargs = _registries()
    kwargs["asset_root"] = tampered_root
    with pytest.raises(AssetGateError, match="hash|size"):
        _resolve_design(specification, **kwargs)


def test_profile_assets_cannot_escape_asset_root_through_directory_symlink(
    tmp_path: Path,
) -> None:
    specification = build_specification(*FAMILY_CASES[0])
    asset_root = tmp_path / "approved"
    asset_root.mkdir()
    (asset_root / "generated").symlink_to(ASSET_ROOT / "generated", target_is_directory=True)
    kwargs = _registries()
    kwargs["asset_root"] = asset_root

    with pytest.raises(AssetGateError, match="symlink|root"):
        _resolve_design(specification, **kwargs)


def test_template_assets_must_be_profile_approved_and_attribution_is_bound() -> None:
    specification = build_specification(*FAMILY_CASES[0])
    kwargs = _registries()
    template_registry = kwargs["template_registry"]
    cover = next(
        item
        for item in template_registry.templates
        if item.template_id == "academic_cover_split_hero.v1"
    )
    kwargs["template_registry"] = TemplateRegistry(
        tuple(
            replace(
                item,
                required_asset_ids=("asset.motif.business-grid.v1",),
            )
            if item.template_id == cover.template_id
            else item
            for item in template_registry.templates
        )
    )
    with pytest.raises(ValueError, match="No compatible design candidates|asset"):
        _resolve_design(specification, **kwargs)

    registry = load_asset_registry(ROOT / "specs" / "assets" / "registry.json")
    academic = registry.get("asset.motif.academic-lines.v1")
    assert academic is not None and academic.license_evidence is not None
    attributed_record = replace(
        academic,
        license_evidence=replace(
            academic.license_evidence,
            attribution_required=True,
            attribution_text="Atelier Aurelia generated motif",
        ),
    )
    attributed_registry = AssetRegistry(
        tuple(
            attributed_record if item.asset_id == academic.asset_id else item
            for item in registry.records
        )
    )
    result = _resolve_design(
        specification,
        **_registries(asset_registry=attributed_registry),
    )
    binding = next(
        item for item in result.plan.asset_bindings if item.asset_id == academic.asset_id
    )
    assert binding.attribution_required is True
    assert binding.attribution_text == "Atelier Aurelia generated motif"


def test_selected_asset_count_is_bounded_before_asset_reads() -> None:
    specification = build_specification(*FAMILY_CASES[0])
    kwargs = _registries()
    registry = kwargs["design_registry"]
    profile = registry.require("academic_editorial.v1")
    oversized = replace(
        profile,
        assets=replace(
            profile.assets,
            allowed_asset_sets=tuple(
                "asset.synthetic-{}".format(index) for index in range(9)
            ),
        ),
    )
    kwargs["design_registry"] = DesignProfileRegistry((oversized,))

    with pytest.raises(AssetGateError, match="selected-asset limit"):
        _resolve_design(specification, **kwargs)


def test_selected_asset_aggregate_bytes_are_bounded(monkeypatch) -> None:
    specification = build_specification(*FAMILY_CASES[0])
    monkeypatch.setattr(
        "planner_generator.product_design.selection.MAX_SELECTED_ASSET_BYTES",
        1,
    )

    with pytest.raises(AssetGateError, match="selected-asset limit"):
        _resolve_design(specification, **_registries())


def test_candidate_local_visual_failure_falls_back_but_infrastructure_failure_stops() -> None:
    specification = build_specification(*FAMILY_CASES[0])
    attempts = 0

    def reject_first(candidate: object) -> SampleEvaluation:
        nonlocal attempts
        attempts += 1
        passed = attempts > 1
        return SampleEvaluation(
            results=(
                QAResult(
                    policy_id="phase3.visual_sample",
                    passed=passed,
                    severity=Severity.HARD,
                    score=1.0 if passed else 0.0,
                    message="passed" if passed else "simulated overflow",
                ),
            ),
            artifact_refs=(),
        )

    result = _resolve_design(
        specification,
        sample_evaluator=reject_first,
        **_registries(),
    )
    assert attempts == 2
    assert tuple(item.decision for item in result.report.attempts) == ("BLOCK", "PASS")
    assert result.report.attempts[0].candidate_id != result.plan.candidate_id

    def infrastructure_failure(_candidate: object) -> SampleEvaluation:
        raise SampleRenderInfrastructureError("renderer unavailable")

    with pytest.raises(SampleRenderInfrastructureError, match="unavailable"):
        _resolve_design(
            specification,
            sample_evaluator=infrastructure_failure,
            **_registries(),
        )
