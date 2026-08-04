from __future__ import annotations

import base64
import html
from pathlib import Path
from typing import List, Tuple

from planner_generator.campaign.io import atomic_write, confined_file_bytes, prepare_directory, sha256_bytes
from planner_generator.campaign.models import VerifiedProductManifest

from .models import DemonstrationArtifact


def render_demonstrations(
    manifest: VerifiedProductManifest,
    *,
    input_root: str | Path,
    output_root: str | Path,
) -> Tuple[DemonstrationArtifact, ...]:
    destination = prepare_directory(output_root)
    artifacts: List[DemonstrationArtifact] = []
    for request in manifest.demonstrations:
        page = manifest.page(request.source_page_id)
        source = confined_file_bytes(input_root, page.relative_path, expected_sha256=page.sha256)
        media_type = page.media_type
        source_uri = f"data:{media_type};base64,{base64.b64encode(source).decode('ascii')}"
        visible_overlay = tuple(
            text
            for values in request.sample_content.values()
            for text in values
        )
        rows = _overlay_rows(request.sample_content)
        svg = _demonstration_svg(
            source_uri=source_uri,
            source_sha256=page.sha256,
            title=f"Filled example · {page.page_role.replace('_', ' ').title()}",
            rows=rows,
        ).encode("utf-8")
        path = atomic_write(destination / f"{request.demonstration_id}.svg", svg)
        artifacts.append(
            DemonstrationArtifact(
                demonstration_id=request.demonstration_id,
                artifact_id=f"demo-{request.demonstration_id}",
                source_artifact_id=page.artifact_id,
                source_page_id=page.page_id,
                source_page_number=page.page_number,
                source_sha256=page.sha256,
                template_id=page.template_id,
                format_id=page.format_id,
                overlay_sections=tuple(request.sample_content),
                visible_text=(*page.visible_text, *visible_overlay),
                output_path=path,
                output_sha256=sha256_bytes(svg),
                width=1200,
                height=1200,
            )
        )
    return tuple(artifacts)


def _overlay_rows(sample_content) -> str:
    blocks = []
    y = 210
    for section, values in sample_content.items():
        blocks.append(
            f'<text x="830" y="{y}" font-size="19" font-weight="700" fill="#25324a">{html.escape(section.replace("_", " ").title())}</text>'
        )
        y += 34
        for value in values:
            blocks.append(
                f'<text x="830" y="{y}" font-size="17" fill="#475569">• {html.escape(value)}</text>'
            )
            y += 30
        y += 18
    return "".join(blocks)


def _demonstration_svg(*, source_uri: str, source_sha256: str, title: str, rows: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="1200" viewBox="0 0 1200 1200" '
        f'data-source-sha256="{source_sha256}">'
        '<rect width="1200" height="1200" fill="#e9edf3"/>'
        '<rect x="70" y="80" width="700" height="1000" rx="24" fill="#ffffff" opacity="0.55"/>'
        f'<image href="{source_uri}" x="90" y="100" width="660" height="960" preserveAspectRatio="xMidYMid meet"/>'
        '<rect x="790" y="100" width="350" height="960" rx="28" fill="#fffdf8"/>'
        f'<text x="830" y="155" font-family="sans-serif" font-size="25" fill="#25324a">{html.escape(title)}</text>'
        f'{rows}'
        '<text x="830" y="1015" font-family="sans-serif" font-size="14" fill="#64748b">Sample content overlay</text>'
        '</svg>'
    )
