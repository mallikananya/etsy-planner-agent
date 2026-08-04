from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from planner_generator.assets.policy import AssetGateError
from planner_generator.assets.registry import AssetRegistry, load_asset_registry
from planner_generator.content_profiles.registry import load_content_profile_registry
from planner_generator.creative_system.design_profiles import load_design_profile_registry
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


@pytest.mark.parametrize(("family_id", "niche_id", "profile_id"), FAMILY_CASES)
def test_three_families_resolve_all_roles_and_formats_deterministically(
    family_id: str, niche_id: str, profile_id: str
) -> None:
    specification = build_specification(family_id, niche_id, profile_id)

    first = resolve_product_design(specification, **_registries())
    second = resolve_product_design(specification, **_registries())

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


def test_different_families_select_meaningfully_different_compositions() -> None:
    resolved = tuple(
        resolve_product_design(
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

    result = resolve_product_design(repeated, **_registries())

    assert len(result.plan.pages) == repeated.declared_page_count
    assert result.plan.pages[0].page_id.endswith("-001")
    assert result.plan.pages[1].page_id.endswith("-002")
    assert result.plan.pages[0].page_role == result.plan.pages[1].page_role == "cover"


def test_design_profile_cannot_change_product_identity_or_semantic_content() -> None:
    specification = build_specification(*FAMILY_CASES[0], product_name="Accepted Academic Planner")
    result = resolve_product_design(specification, **_registries())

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
        resolve_product_design(wrong_brand, **_registries())

    long_title = replace(
        specification,
        identity=replace(
            specification.identity,
            product_name="One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen",
        ),
    )
    with pytest.raises(ValueError, match="title|word"):
        resolve_product_design(long_title, **_registries())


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
        resolve_product_design(incomplete, sample_evaluator=evaluator, **_registries())
    assert called is False

    mismatched = replace(
        build_specification(*FAMILY_CASES[0]).design_intent,
        niche_profile_id="home_management",
    )
    specification = replace(build_specification(*FAMILY_CASES[0]), design_intent=mismatched)
    with pytest.raises(ValueError, match="not compatible"):
        resolve_product_design(specification, **_registries())


def test_unapproved_or_tampered_profile_asset_cannot_enter_a_design_plan(tmp_path: Path) -> None:
    specification = build_specification(*FAMILY_CASES[0])
    with pytest.raises(AssetGateError, match="not registered"):
        resolve_product_design(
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
        resolve_product_design(specification, **kwargs)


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

    result = resolve_product_design(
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
        resolve_product_design(
            specification,
            sample_evaluator=infrastructure_failure,
            **_registries(),
        )
