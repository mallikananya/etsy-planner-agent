from __future__ import annotations

import json
from pathlib import Path

from planner_generator.product_design.samples import render_candidate_samples
from planner_generator.product_design.selection import resolve_product_design

from .helpers import FAMILY_CASES, build_specification
from .test_selection import ASSET_ROOT, _registries


def test_lightweight_sample_renderer_writes_hash_bound_representative_artifacts(
    tmp_path: Path,
) -> None:
    specification = build_specification(*FAMILY_CASES[0])

    result = resolve_product_design(
        specification,
        sample_evaluator=lambda candidate: render_candidate_samples(
            candidate, tmp_path, asset_root=ASSET_ROOT
        ),
        **_registries(),
    )

    manifest_path = tmp_path / result.plan.candidate_id / "sample-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["candidate_id"] == result.plan.candidate_id
    assert manifest["plan_sha256"] == result.plan.plan_sha256
    assert manifest["artifacts"]
    assert {item["sample_role"] for item in manifest["artifacts"]}.issuperset(
        {"cover", "defining_interior", "dense", "simple", "print_adaptation"}
    )
    assert any(item["sample_role"] == "tablet_navigation" for item in manifest["artifacts"])
    for artifact in manifest["artifacts"]:
        path = manifest_path.parent / artifact["relative_path"]
        assert path.is_file()
        assert path.stat().st_size == artifact["size_bytes"]
    cover = next(
        item for item in manifest["artifacts"] if item["sample_role"] == "cover"
    )
    assert "data:image/png;base64" in (
        manifest_path.parent / cover["relative_path"]
    ).read_text(encoding="utf-8")
    contact_sheet = manifest_path.parent / "minimal-contact-sheet.svg"
    assert contact_sheet.is_file()
    assert "data:image/svg+xml;base64" in contact_sheet.read_text(encoding="utf-8")
    assert {item["sample_role"] for item in manifest["artifacts"]}.issuperset(
        {"print_adaptation", "low_ink", "tablet_navigation"}
    )

    page = result.plan.pages[0]
    adaptations = {item.adapter_id: item for item in page.adaptations}
    assert adaptations["us_letter_print.v1"].dimensions != adaptations["a4_print.v1"].dimensions
    assert adaptations["tablet_4_3.v1"].navigation_visible is True
    assert adaptations["low_ink.v1"].decorations == ()

    low_ink = next(
        item for item in manifest["artifacts"] if item["sample_role"] == "low_ink"
    )
    low_ink_svg = (manifest_path.parent / low_ink["relative_path"]).read_text(
        encoding="utf-8"
    )
    assert "data:image/png;base64" not in low_ink_svg
    assert "Content" in low_ink_svg


def test_known_failure_condition_blocks_candidate_and_uses_real_fallback(
    tmp_path: Path,
) -> None:
    specification = build_specification(
        *FAMILY_CASES[0],
        content_overrides={
            "weekly_schedule": {
                "top_priorities": ["priority-{}".format(index) for index in range(6)]
            }
        },
    )

    result = resolve_product_design(
        specification,
        sample_evaluator=lambda candidate: render_candidate_samples(
            candidate, tmp_path, asset_root=ASSET_ROOT
        ),
        **_registries(),
    )

    assert result.report.attempts[0].decision == "BLOCK"
    assert result.report.attempts[-1].decision == "PASS"
    weekly = next(page for page in result.plan.pages if page.page_role == "weekly_schedule")
    assert weekly.template_id == "weekly_academic_schedule.v1"
    assert "more_than_five_top_priorities" in result.report.attempts[0].reasons[0]


def test_three_design_profiles_render_visibly_distinct_samples(tmp_path: Path) -> None:
    cover_samples = []
    for family_id, niche_id, profile_id in FAMILY_CASES:
        profile_root = tmp_path / profile_id
        resolution = resolve_product_design(
            build_specification(family_id, niche_id, profile_id),
            sample_evaluator=lambda candidate, root=profile_root: render_candidate_samples(
                candidate, root, asset_root=ASSET_ROOT
            ),
            **_registries(),
        )
        sample_root = profile_root / resolution.plan.candidate_id
        manifest = json.loads(
            (sample_root / "sample-manifest.json").read_text(encoding="utf-8")
        )
        cover = next(
            item for item in manifest["artifacts"] if item["sample_role"] == "cover"
        )
        content = (sample_root / cover["relative_path"]).read_text(encoding="utf-8")
        assert resolution.plan.palette[0] in content
        assert resolution.plan.design_profile_id == profile_id
        cover_samples.append(content)

    assert len(set(cover_samples)) == 3
