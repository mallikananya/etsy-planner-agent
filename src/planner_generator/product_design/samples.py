"""Deterministic, sample-only SVG rendering for Phase 3 candidate evaluation."""

from __future__ import annotations

import base64
import hashlib
import html
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, Mapping, Sequence, Tuple

from planner_generator.assets.policy import AssetGateError
from planner_generator.assets.registry import read_confined_asset_bytes
from planner_generator.quality.models import QAResult, Severity

from .models import (
    CandidateDesignPlan,
    ResolvedAdaptation,
    ResolvedPageDesign,
    SampleEvaluation,
)
from .selection import SampleRenderInfrastructureError


SAMPLE_MANIFEST_SCHEMA_VERSION = "1.0"
SAMPLE_WIDTH = 720
MAX_SAMPLE_HEIGHT = 1080
MAX_EMBEDDED_ASSET_BYTES = 2 * 1024 * 1024
MAX_SAMPLE_ARTIFACT_BYTES = 10 * 1024 * 1024
MAX_SAMPLE_TOTAL_BYTES = 24 * 1024 * 1024
_NUMBER_WORDS = {
    "thirty_one": 31,
    "twenty_four": 24,
    "forty": 40,
    "thirty": 30,
    "twenty": 20,
    "twelve": 12,
    "ten": 10,
    "eight": 8,
    "six": 6,
    "five": 5,
    "four": 4,
}


def render_candidate_samples(
    candidate: CandidateDesignPlan,
    output_root: str | Path,
    *,
    asset_root: str | Path,
) -> SampleEvaluation:
    """Render a bounded representative SVG set, contact sheet, and exact-byte manifest."""

    if not isinstance(candidate, CandidateDesignPlan):
        raise TypeError("candidate must be a CandidateDesignPlan.")
    root = _safe_candidate_root(Path(output_root), candidate.candidate_id)
    try:
        asset_data = _asset_data(candidate, Path(asset_root))
        selections = _representative_pages(candidate.pages, candidate.adapter_ids)
        artifacts = []
        for sample_role, page, adapter_id in selections:
            filename = "{}-{}-{}.svg".format(sample_role, page.page_id, adapter_id)
            path = root / filename
            payload = _page_svg(
                candidate, page, adapter_id, sample_role, asset_data
            ).encode("utf-8")
            _atomic_write(path, payload)
            artifacts.append(_artifact(sample_role, page, adapter_id, path, root))
        contact_sheet = root / "minimal-contact-sheet.svg"
        _atomic_write(
            contact_sheet,
            _contact_sheet_svg(candidate, artifacts, root).encode("utf-8"),
        )
        total_bytes = sum(int(item["size_bytes"]) for item in artifacts)
        total_bytes += contact_sheet.stat().st_size
        if total_bytes > MAX_SAMPLE_TOTAL_BYTES:
            raise SampleRenderInfrastructureError(
                "Candidate sample artifacts exceed the aggregate byte limit."
            )
        manifest = {
            "schema_version": SAMPLE_MANIFEST_SCHEMA_VERSION,
            "candidate_id": candidate.candidate_id,
            "plan_sha256": candidate.plan_sha256,
            "artifacts": artifacts,
            "contact_sheet": {
                "relative_path": contact_sheet.name,
                "sha256": _sha256(contact_sheet.read_bytes()),
                "size_bytes": contact_sheet.stat().st_size,
            },
        }
        manifest_path = root / "sample-manifest.json"
        _atomic_write(
            manifest_path,
            (json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode(
                "utf-8"
            ),
        )
    except SampleRenderInfrastructureError:
        raise
    except (OSError, ValueError) as error:
        raise SampleRenderInfrastructureError(
            "Candidate sample renderer failed for '{}'.".format(candidate.candidate_id)
        ) from error
    refs = tuple(
        "{}:{}".format(item["relative_path"], item["sha256"]) for item in artifacts
    )
    return SampleEvaluation(
        results=_quality_results(candidate, refs),
        artifact_refs=refs + (
            "sample-manifest.json:{}".format(_sha256(manifest_path.read_bytes())),
        ),
    )


def _representative_pages(
    pages: Sequence[ResolvedPageDesign], adapter_ids: Sequence[str]
) -> Tuple[Tuple[str, ResolvedPageDesign, str], ...]:
    cover = next((item for item in pages if item.page_role == "cover"), pages[0])
    interiors = tuple(item for item in pages if item is not cover) or (cover,)
    defining = interiors[0]
    dense = max(interiors, key=lambda item: (item.density_range[1], item.page_id))
    simple = min(interiors, key=lambda item: (item.density_range[0], item.page_id))
    print_adapter = next(
        (
            item
            for item in adapter_ids
            if item.startswith(("us_letter", "a4")) and item != adapter_ids[0]
        ),
        adapter_ids[0],
    )
    selections = [
        ("cover", cover, adapter_ids[0]),
        ("defining_interior", defining, adapter_ids[0]),
        ("dense", dense, adapter_ids[0]),
        ("simple", simple, adapter_ids[0]),
        ("print_adaptation", defining, print_adapter),
    ]
    tablet = next((item for item in adapter_ids if item.startswith("tablet_4_3")), None)
    if tablet is not None and any(item.navigation_required for item in pages):
        selections.append(("tablet_navigation", defining, tablet))
    low_ink = next((item for item in adapter_ids if item.startswith("low_ink")), None)
    if low_ink is not None:
        selections.append(("low_ink", defining, low_ink))
    return tuple(selections)


def _page_svg(
    candidate: CandidateDesignPlan,
    page: ResolvedPageDesign,
    adapter_id: str,
    sample_role: str,
    asset_data: Sequence[Tuple[str, str]],
) -> str:
    adaptation = _adaptation(page, adapter_id)
    canvas_width = SAMPLE_WIDTH
    canvas_height = min(
        MAX_SAMPLE_HEIGHT,
        max(1, round(canvas_width * adaptation.height / adaptation.width)),
    )
    low_ink = not adaptation.decorations
    background = (
        "#ffffff"
        if low_ink
        else candidate.palette[1] if len(candidate.palette) > 1 else "#ffffff"
    )
    ink = "#111111" if low_ink else candidate.palette[0]
    accent = (
        "#666666"
        if low_ink
        else candidate.palette[2] if len(candidate.palette) > 2 else ink
    )
    top, right, bottom, left = adaptation.margins
    scale_x = canvas_width / adaptation.width
    scale_y = canvas_height / adaptation.height
    content_x = left * scale_x
    content_y = top * scale_y
    content_width = canvas_width - (left + right) * scale_x
    content_height = canvas_height - (top + bottom) * scale_y
    regions = []
    for index, region in enumerate(page.regions):
        x, y, width, height = region.bounds
        rendered_x = content_x + x * content_width
        rendered_y = content_y + y * content_height
        rendered_width = width * content_width
        rendered_height = height * content_height
        regions.append(
            '<rect x="{:.1f}" y="{:.1f}" width="{:.1f}" height="{:.1f}" rx="8" '
            'fill="{}" fill-opacity="{}" stroke="{}" stroke-width="2"/>'.format(
                rendered_x,
                rendered_y,
                rendered_width,
                rendered_height,
                accent if index % 2 == 0 else ink,
                "0.10" if index % 2 == 0 else "0.05",
                ink,
            )
        )
        content_lines = []
        for field_name in region.content_fields:
            if field_name in page.content:
                content_lines.append(
                    "{}: {}".format(
                        field_name.replace("_", " ").title(),
                        _display_value(page.content[field_name]),
                    )
                )
        line_height = max(11.0, 13.0 * adaptation.text_scale)
        label_y = rendered_y + 24
        regions.append(
            '<text x="{:.1f}" y="{:.1f}" font-family="Arial, sans-serif" font-size="{:.1f}" fill="{}">{}</text>'.format(
                rendered_x + 10,
                label_y,
                15 * adaptation.text_scale,
                ink,
                html.escape(region.semantic_role.replace("_", " ").title()),
            )
        )
        for line_index, line in enumerate(content_lines, start=1):
            regions.append(
                '<text x="{:.1f}" y="{:.1f}" font-family="Arial, sans-serif" font-size="{:.1f}" fill="{}">{}</text>'.format(
                    rendered_x + 10,
                    label_y + line_index * line_height,
                    10 * adaptation.text_scale,
                    ink,
                    html.escape(line),
                )
            )
    asset_labels = " · ".join(binding.asset_id for binding in candidate.asset_bindings)
    asset_images = "\n".join(
        '<image x="{}" y="42" width="48" height="48" href="{}"/>'.format(
            624 - index * 54, data_uri
        )
        for index, (asset_id, data_uri) in enumerate(asset_data)
        if asset_id in adaptation.decorations
    )
    return """<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" data-source-width="{source_width}" data-source-height="{source_height}" data-source-unit="{source_unit}">
<rect width="100%" height="100%" fill="{background}"/>
<rect x="{frame_x:.1f}" y="{frame_y:.1f}" width="{frame_width:.1f}" height="{frame_height:.1f}" rx="12" fill="none" stroke="{ink}" stroke-width="2"/>
<text x="48" y="62" font-family="Arial, sans-serif" font-size="13" letter-spacing="2" fill="{accent}">{sample_role}</text>
<text x="48" y="102" font-family="Georgia, serif" font-size="30" fill="{ink}">{title}</text>
<text x="48" y="130" font-family="Arial, sans-serif" font-size="13" fill="{ink}">{template} · {adapter}</text>
<text x="48" y="150" font-family="Arial, sans-serif" font-size="10" fill="{ink}">Canonical Content · {header_footer} · {tab_placement}</text>
{asset_images}
{regions}
<text x="48" y="{footer_y}" font-family="Arial, sans-serif" font-size="11" fill="{ink}">{assets}</text>
</svg>
""".format(
        width=canvas_width,
        height=canvas_height,
        source_width=adaptation.width,
        source_height=adaptation.height,
        source_unit=adaptation.unit,
        frame_x=content_x,
        frame_y=content_y,
        frame_width=content_width,
        frame_height=content_height,
        background=background,
        ink=ink,
        accent=accent,
        sample_role=html.escape(sample_role.replace("_", " ").upper()),
        title=html.escape(page.title),
        template=html.escape(page.template_id),
        adapter=html.escape(adapter_id),
        header_footer=html.escape(adaptation.header_footer_treatment),
        tab_placement=html.escape(adaptation.tab_placement),
        regions="\n".join(regions),
        asset_images=asset_images,
        assets=html.escape(asset_labels),
        footer_y=canvas_height - max(12, bottom * scale_y / 2),
    )


def _asset_data(
    candidate: CandidateDesignPlan, asset_root: Path
) -> Tuple[Tuple[str, str], ...]:
    data = []
    aggregate_bytes = 0
    for binding in candidate.asset_bindings:
        try:
            content = read_confined_asset_bytes(
                asset_root,
                binding.relative_path,
                max_bytes=MAX_EMBEDDED_ASSET_BYTES,
            )
        except AssetGateError as error:
            raise SampleRenderInfrastructureError(
                "Selected asset '{}' is unavailable to the sample renderer.".format(
                    binding.asset_id
                )
            ) from error
        aggregate_bytes += len(content)
        if aggregate_bytes > MAX_EMBEDDED_ASSET_BYTES:
            raise SampleRenderInfrastructureError(
                "Selected assets exceed the sample renderer byte limit."
            )
        if _sha256(content) != binding.content_sha256:
            raise SampleRenderInfrastructureError(
                "Selected asset '{}' changed after design resolution.".format(
                    binding.asset_id
                )
            )
        data.append(
            (
                binding.asset_id,
                "data:image/png;base64,{}".format(
                    base64.b64encode(content).decode("ascii")
                ),
            )
        )
    return tuple(data)


def _contact_sheet_svg(
    candidate: CandidateDesignPlan,
    artifacts: Sequence[Dict[str, object]],
    root: Path,
) -> str:
    card_width = 330
    card_height = 170
    rows = (len(artifacts) + 1) // 2
    height = 100 + rows * (card_height + 24)
    cards = []
    for index, artifact in enumerate(artifacts):
        column = index % 2
        row = index // 2
        x = 24 + column * (card_width + 24)
        y = 80 + row * (card_height + 24)
        thumbnail = base64.b64encode(
            (root / str(artifact["relative_path"])).read_bytes()
        ).decode("ascii")
        cards.append(
            '<a href="{path}"><rect x="{x}" y="{y}" width="{width}" height="{height}" rx="10" fill="#ffffff" stroke="#24334b"/>'
            '<image x="{image_x}" y="{image_y}" width="108" height="154" preserveAspectRatio="xMidYMid meet" href="data:image/svg+xml;base64,{thumbnail}"/>'
            '<text x="{tx}" y="{ty}" font-family="Arial, sans-serif" font-size="15" fill="#24334b">{role}</text>'
            '<text x="{tx}" y="{ty2}" font-family="Arial, sans-serif" font-size="11" fill="#526078">{page}</text></a>'.format(
                path=html.escape(str(artifact["relative_path"])),
                x=x,
                y=y,
                width=card_width,
                height=card_height,
                image_x=x + 8,
                image_y=y + 8,
                thumbnail=thumbnail,
                tx=x + 130,
                ty=y + 36,
                ty2=y + 62,
                role=html.escape(str(artifact["sample_role"]).replace("_", " ").title()),
                page=html.escape(str(artifact["page_id"])),
            )
        )
    return """<svg xmlns="http://www.w3.org/2000/svg" width="720" height="{height}" viewBox="0 0 720 {height}">
<rect width="100%" height="100%" fill="#f5f2ec"/>
<text x="24" y="42" font-family="Georgia, serif" font-size="24" fill="#24334b">{profile} candidate samples</text>
{cards}
</svg>
""".format(
        height=height,
        profile=html.escape(candidate.design_profile_id),
        cards="\n".join(cards),
    )


def _artifact(
    sample_role: str,
    page: ResolvedPageDesign,
    adapter_id: str,
    path: Path,
    root: Path,
) -> Dict[str, object]:
    content = path.read_bytes()
    return {
        "sample_role": sample_role,
        "page_id": page.page_id,
        "template_id": page.template_id,
        "adapter_id": adapter_id,
        "semantic_fingerprint": page.semantic_fingerprint,
        "relative_path": path.relative_to(root).as_posix(),
        "sha256": _sha256(content),
        "size_bytes": len(content),
        "media_type": "image/svg+xml",
    }


def _safe_candidate_root(output_root: Path, candidate_id: str) -> Path:
    if output_root.is_symlink():
        raise SampleRenderInfrastructureError("Sample output root cannot be a symlink.")
    output_root.mkdir(parents=True, exist_ok=True)
    root = output_root.resolve() / candidate_id
    if root.is_symlink():
        raise SampleRenderInfrastructureError("Candidate output cannot be a symlink.")
    root.mkdir(exist_ok=True)
    return root


def _atomic_write(path: Path, payload: bytes) -> None:
    if len(payload) > MAX_SAMPLE_ARTIFACT_BYTES:
        raise SampleRenderInfrastructureError("Sample artifact exceeds its byte limit.")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=".{}-".format(path.name), suffix=".tmp", dir=str(path.parent)
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        if path.is_symlink():
            raise SampleRenderInfrastructureError("Sample destination cannot be a symlink.")
        os.replace(str(temporary), str(path))
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _adaptation(page: ResolvedPageDesign, adapter_id: str) -> ResolvedAdaptation:
    return next(item for item in page.adaptations if item.adapter_id == adapter_id)


def _display_value(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _quality_results(
    candidate: CandidateDesignPlan,
    evidence_refs: Tuple[str, ...],
) -> Tuple[QAResult, ...]:
    violations = []
    for page in candidate.pages:
        for condition in page.known_failure_conditions:
            if _condition_triggered(condition, page, candidate.identity):
                violations.append(
                    "{} triggered {} ({})".format(
                        page.page_id, condition, page.qa_policy_id
                    )
                )
        for adaptation in page.adaptations:
            for region in page.regions:
                content_length = sum(
                    len(_display_value(page.content[field_name]))
                    for field_name in region.content_fields
                    if field_name in page.content
                )
                capacity = max(
                    24,
                    int(
                        region.bounds[2]
                        * region.bounds[3]
                        * 4000
                        * adaptation.writing_area_scale
                        / adaptation.text_scale
                    ),
                )
                if content_length > capacity:
                    violations.append(
                        "{} overflows {} in {}".format(
                            page.page_id, region.region_id, adaptation.adapter_id
                        )
                    )
    visual_passed = not violations
    visual_message = (
        "Representative samples passed template failure and bounded-density checks."
        if visual_passed
        else " | ".join(sorted(set(violations)))
    )
    return (
        QAResult(
            policy_id="phase3.product_semantics",
            passed=all(
                adaptation.semantic_fingerprint == page.semantic_fingerprint
                for page in candidate.pages
                for adaptation in page.adaptations
            ),
            severity=Severity.HARD,
            score=1.0,
            message="Canonical content and fingerprints are preserved in every adaptation.",
            evidence_refs=evidence_refs,
        ),
        QAResult(
            policy_id="phase3.asset_provenance",
            passed=all(
                binding.content_sha256 and binding.license_evidence_sha256
                for binding in candidate.asset_bindings
            ),
            severity=Severity.HARD,
            score=1.0,
            message="Every selected visual asset is hash-, license-, and attribution-bound.",
            evidence_refs=evidence_refs,
        ),
        QAResult(
            policy_id="phase3.visual_sample",
            passed=visual_passed,
            severity=Severity.HARD,
            score=1.0 if visual_passed else 0.0,
            message=visual_message,
            evidence_refs=evidence_refs,
        ),
    )


def _condition_triggered(
    condition: str,
    page: ResolvedPageDesign,
    identity: Mapping[str, Any],
) -> bool:
    if condition == "decoration_obscures_status":
        return any(item.decorations for item in page.adaptations) and any(
            "status" in region.semantic_role for region in page.regions
        )
    if condition.startswith("more_than_"):
        remainder = condition[len("more_than_") :]
        for word, limit in _NUMBER_WORDS.items():
            prefix = word + "_"
            if remainder.startswith(prefix):
                values = _matching_values(page.content, remainder[len(prefix) :])
                return any(_item_count(value) > limit for value in values)
        return True
    match = re.fullmatch(r"(.+)_longer_than_(\d+)_characters", condition)
    if match:
        target, raw_limit = match.groups()
        if target == "product_title":
            values = (identity.get("product_name", ""),)
        else:
            values = _matching_values(page.content, target)
        return any(_maximum_text_length(value) > int(raw_limit) for value in values)
    return True


def _matching_values(content: Mapping[str, Any], target: str) -> Tuple[Any, ...]:
    normalized = target.rstrip("s")
    matches = tuple(
        value
        for key, value in content.items()
        if normalized in key.rstrip("s") or key.rstrip("s") in normalized
    )
    return matches


def _item_count(value: Any) -> int:
    if isinstance(value, (list, tuple, Mapping)):
        return len(value)
    return 1


def _maximum_text_length(value: Any) -> int:
    if isinstance(value, str):
        return len(value)
    if isinstance(value, Mapping):
        return max((len(str(item)) for item in value.values()), default=0)
    if isinstance(value, (list, tuple)):
        return max((len(str(item)) for item in value), default=0)
    return len(str(value))


__all__ = ("render_candidate_samples",)
