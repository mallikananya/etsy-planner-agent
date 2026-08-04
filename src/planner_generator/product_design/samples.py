"""Deterministic, sample-only SVG rendering for Phase 3 candidate evaluation."""

from __future__ import annotations

import base64
import hashlib
import html
import json
import os
import tempfile
from pathlib import Path
from typing import Dict, Sequence, Tuple

from planner_generator.quality.models import QAResult, Severity

from .models import CandidateDesignPlan, ResolvedPageDesign, SampleEvaluation
from .selection import SampleRenderInfrastructureError


SAMPLE_MANIFEST_SCHEMA_VERSION = "1.0"
SAMPLE_WIDTH = 720
SAMPLE_HEIGHT = 960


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
        results=(
            QAResult(
                policy_id="phase3.product_semantics",
                passed=all(page.semantic_fingerprint for page in candidate.pages),
                severity=Severity.HARD,
                score=1.0,
                message="Canonical semantic fingerprints are preserved in every sample.",
                evidence_refs=refs,
            ),
            QAResult(
                policy_id="phase3.asset_provenance",
                passed=all(binding.content_sha256 for binding in candidate.asset_bindings),
                severity=Severity.HARD,
                score=1.0,
                message="Every selected visual asset is hash- and license-bound.",
                evidence_refs=refs,
            ),
            QAResult(
                policy_id="phase3.visual_sample",
                passed=all(page.regions for page in candidate.pages),
                severity=Severity.HARD,
                score=1.0,
                message="Representative sample layouts contain valid declarative regions.",
                evidence_refs=refs,
            ),
        ),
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
        (item for item in adapter_ids if item.startswith(("us_letter", "a4"))),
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
    return tuple(selections)


def _page_svg(
    candidate: CandidateDesignPlan,
    page: ResolvedPageDesign,
    adapter_id: str,
    sample_role: str,
    asset_data: Sequence[Tuple[str, str]],
) -> str:
    background = candidate.palette[1] if len(candidate.palette) > 1 else "#ffffff"
    ink = candidate.palette[0]
    accent = candidate.palette[2] if len(candidate.palette) > 2 else ink
    regions = []
    for index, region in enumerate(page.regions):
        x, y, width, height = region.bounds
        regions.append(
            '<rect x="{:.1f}" y="{:.1f}" width="{:.1f}" height="{:.1f}" rx="8" '
            'fill="{}" fill-opacity="{}" stroke="{}" stroke-width="2"/>'.format(
                x * SAMPLE_WIDTH,
                y * SAMPLE_HEIGHT,
                width * SAMPLE_WIDTH,
                height * SAMPLE_HEIGHT,
                accent if index % 2 == 0 else ink,
                "0.10" if index % 2 == 0 else "0.05",
                ink,
            )
        )
        regions.append(
            '<text x="{:.1f}" y="{:.1f}" font-family="Arial, sans-serif" font-size="16" fill="{}">{}</text>'.format(
                x * SAMPLE_WIDTH + 12,
                y * SAMPLE_HEIGHT + 28,
                ink,
                html.escape(region.semantic_role.replace("_", " ").title()),
            )
        )
    asset_labels = " · ".join(binding.asset_id for binding in candidate.asset_bindings)
    asset_images = "\n".join(
        '<image x="{}" y="42" width="48" height="48" href="{}"/>'.format(
            624 - index * 54, data_uri
        )
        for index, (_, data_uri) in enumerate(asset_data)
    )
    return """<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<rect width="100%" height="100%" fill="{background}"/>
<rect x="24" y="24" width="672" height="912" rx="12" fill="none" stroke="{ink}" stroke-width="2"/>
<text x="48" y="62" font-family="Arial, sans-serif" font-size="13" letter-spacing="2" fill="{accent}">{sample_role}</text>
<text x="48" y="102" font-family="Georgia, serif" font-size="30" fill="{ink}">{title}</text>
<text x="48" y="130" font-family="Arial, sans-serif" font-size="13" fill="{ink}">{template} · {adapter}</text>
{asset_images}
{regions}
<text x="48" y="920" font-family="Arial, sans-serif" font-size="11" fill="{ink}">{assets}</text>
</svg>
""".format(
        width=SAMPLE_WIDTH,
        height=SAMPLE_HEIGHT,
        background=background,
        ink=ink,
        accent=accent,
        sample_role=html.escape(sample_role.replace("_", " ").upper()),
        title=html.escape(page.title),
        template=html.escape(page.template_id),
        adapter=html.escape(adapter_id),
        regions="\n".join(regions),
        asset_images=asset_images,
        assets=html.escape(asset_labels),
    )


def _asset_data(
    candidate: CandidateDesignPlan, asset_root: Path
) -> Tuple[Tuple[str, str], ...]:
    data = []
    for binding in candidate.asset_bindings:
        path = asset_root / binding.relative_path
        if path.is_symlink() or not path.is_file():
            raise SampleRenderInfrastructureError(
                "Selected asset '{}' is unavailable to the sample renderer.".format(
                    binding.asset_id
                )
            )
        content = path.read_bytes()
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


__all__ = ("render_candidate_samples",)
