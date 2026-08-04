from __future__ import annotations

import base64
import html
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

from planner_generator.campaign.io import atomic_write, prepare_directory, sha256_bytes

from .models import CampaignPlan, SlideBrief


@dataclass(frozen=True)
class RenderedSlide:
    artifact_id: str
    order: int
    slide_type: str
    claim_id: str
    proof_artifact_id: str
    output_path: Path
    output_sha256: str
    width: int = 2000
    height: int = 1600

    def to_dict(self) -> Dict[str, Any]:
        return {
            "artifact_id": self.artifact_id,
            "order": self.order,
            "slide_type": self.slide_type,
            "claim_id": self.claim_id,
            "proof_artifact_id": self.proof_artifact_id,
            "output_path": str(self.output_path),
            "output_sha256": self.output_sha256,
            "width": self.width,
            "height": self.height,
        }


def render_campaign(
    campaign: CampaignPlan,
    *,
    output_root: str | Path,
) -> Tuple[RenderedSlide, ...]:
    destination = prepare_directory(output_root)
    mockups = {item.artifact_id: item for item in campaign.mockups}
    slides: List[RenderedSlide] = []
    for brief in campaign.slides:
        mockup = mockups[brief.selected_mockup_id]
        source = mockup.output_path.read_bytes()
        if sha256_bytes(source) != mockup.output_sha256:
            raise ValueError("Mockup hash changed before carousel rendering.")
        uri = "data:image/svg+xml;base64," + base64.b64encode(source).decode("ascii")
        content = _slide_svg(brief, uri, mockup.output_sha256).encode("utf-8")
        path = atomic_write(
            destination / f"{brief.order:02d}-{brief.slide_type}.svg",
            content,
        )
        slides.append(
            RenderedSlide(
                artifact_id=f"slide-{brief.order:02d}-{brief.slide_type}",
                order=brief.order,
                slide_type=brief.slide_type,
                claim_id=brief.verified_claim_id,
                proof_artifact_id=brief.visible_proof_artifact_id,
                output_path=path,
                output_sha256=sha256_bytes(content),
            )
        )
    return tuple(slides)


def render_contact_sheet(
    slides: Sequence[RenderedSlide],
    *,
    destination: str | Path,
    title: str,
    thumbnail: bool = False,
) -> Path:
    if not slides:
        raise ValueError("Contact sheets require rendered slides.")
    columns = 3 if not thumbnail else 5
    cell_width = 420 if not thumbnail else 240
    cell_height = 370 if not thumbnail else 220
    rows = (len(slides) + columns - 1) // columns
    width = columns * cell_width + 80
    height = rows * cell_height + 140
    images = []
    for index, slide in enumerate(slides):
        content = slide.output_path.read_bytes()
        if sha256_bytes(content) != slide.output_sha256:
            raise ValueError("Carousel slide hash changed before contact-sheet rendering.")
        uri = "data:image/svg+xml;base64," + base64.b64encode(content).decode("ascii")
        x = 40 + (index % columns) * cell_width
        y = 100 + (index // columns) * cell_height
        preview_width = cell_width - 30
        preview_height = int(preview_width * 0.8)
        images.append(
            f'<image href="{uri}" x="{x}" y="{y}" width="{preview_width}" height="{preview_height}" preserveAspectRatio="xMidYMid meet"/>'
            f'<text x="{x}" y="{y + preview_height + 28}" font-family="sans-serif" font-size="15" fill="#475569">{slide.order:02d} · {html.escape(slide.slide_type.replace("_", " ").title())}</text>'
        )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
        '<rect width="100%" height="100%" fill="#f5f3ef"/>'
        f'<text x="40" y="58" font-family="sans-serif" font-size="28" font-weight="700" fill="#25324a">{html.escape(title)}</text>'
        f'{"".join(images)}</svg>'
    ).encode("utf-8")
    return atomic_write(destination, svg)


def render_mockup_contact_sheet(
    mockups: Sequence[Any],
    *,
    destination: str | Path,
) -> Path:
    if not mockups:
        raise ValueError("Mockup contact sheets require mockups.")
    columns = 3
    cell_width = 430
    cell_height = 390
    rows = (len(mockups) + columns - 1) // columns
    width = columns * cell_width + 80
    height = rows * cell_height + 140
    images = []
    for index, mockup in enumerate(mockups):
        content = mockup.output_path.read_bytes()
        if sha256_bytes(content) != mockup.output_sha256:
            raise ValueError("Mockup hash changed before contact-sheet rendering.")
        uri = "data:image/svg+xml;base64," + base64.b64encode(content).decode("ascii")
        x = 40 + (index % columns) * cell_width
        y = 100 + (index // columns) * cell_height
        images.append(
            f'<image href="{uri}" x="{x}" y="{y}" width="400" height="300" preserveAspectRatio="xMidYMid meet"/>'
            f'<text x="{x}" y="{y + 330}" font-family="sans-serif" font-size="15" fill="#475569">{html.escape(mockup.mockup_type.replace("_", " ").title())}</text>'
        )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
        '<rect width="100%" height="100%" fill="#f5f3ef"/>'
        '<text x="40" y="58" font-family="sans-serif" font-size="28" font-weight="700" fill="#25324a">Mockup Contact Sheet</text>'
        f'{"".join(images)}</svg>'
    ).encode("utf-8")
    return atomic_write(destination, svg)


def _slide_svg(brief: SlideBrief, mockup_uri: str, mockup_sha256: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="2000" height="1600" viewBox="0 0 2000 1600" '
        f'data-claim-id="{brief.verified_claim_id}" data-proof-artifact-id="{brief.visible_proof_artifact_id}" '
        f'data-proof-sha256="{mockup_sha256}">'
        '<rect width="2000" height="1600" fill="#f4f1eb"/>'
        '<rect x="96" y="96" width="1808" height="1408" rx="56" fill="#fffdf8"/>'
        f'<text x="180" y="260" font-family="sans-serif" font-size="34" fill="#657186">{html.escape(brief.slide_type.replace("_", " ").upper())}</text>'
        f'<text x="180" y="370" font-family="sans-serif" font-size="68" font-weight="700" fill="#25324a">{html.escape(brief.primary_message)}</text>'
        f'<image href="{mockup_uri}" x="250" y="470" width="1500" height="900" preserveAspectRatio="xMidYMid meet"/>'
        f'<text x="180" y="1450" font-family="sans-serif" font-size="25" fill="#59657a">{html.escape(brief.buyer_question)}</text>'
        '</svg>'
    )
