from __future__ import annotations

import base64
import html
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Sequence, Tuple

from planner_generator.campaign.io import atomic_write, confined_file_bytes, prepare_directory, sha256_bytes
from planner_generator.campaign.models import ProductPageArtifact, VerifiedProductManifest
from planner_generator.demonstrations.models import DemonstrationArtifact

from .models import MockupArtifact


@dataclass(frozen=True)
class _Source:
    artifact_id: str
    canonical_artifact_id: str
    sha256: str
    canonical_page_sha256: str
    page_number: int
    media_type: str
    content: bytes
    visible_text: Tuple[str, ...]


def compose_mockups(
    manifest: VerifiedProductManifest,
    *,
    demonstrations: Sequence[DemonstrationArtifact],
    input_root: str | Path,
    output_root: str | Path,
) -> Tuple[MockupArtifact, ...]:
    destination = prepare_directory(output_root)
    selected_pages = _select_page_records(manifest)
    source_by_artifact = {
        page.artifact_id: _page_source(page, input_root) for page in selected_pages
    }
    pages = tuple(
        source_by_artifact[page.artifact_id]
        for page in manifest.pages
        if page.artifact_id in source_by_artifact
    )
    demos = tuple(_demo_source(item) for item in demonstrations)
    page_by_artifact = {item.artifact_id: item for item in manifest.pages}
    print_pages = tuple(source for source in pages if "print" in page_by_artifact[source.artifact_id].format_id)
    tablet_pages = tuple(source for source in pages if "tablet" in page_by_artifact[source.artifact_id].format_id)
    definitions: List[Tuple[str, Tuple[_Source, ...], str]] = []
    definitions.append(("tablet_hero", (tablet_pages or pages)[:1], "Digital planning proof"))
    definitions.append(("printable_stack", (print_pages or pages)[:2], "Printable page proof"))
    definitions.append(("page_cascade", pages[: min(3, len(pages))], "Real page overview"))
    if demos:
        definitions.append(("feature_demonstration", demos[:1], "Completed example"))
    if print_pages and tablet_pages:
        definitions.append(("digital_print_comparison", (tablet_pages[0], print_pages[0]), "Coordinated formats"))
    return tuple(
        _write_mockup(destination, mockup_type, sources, label)
        for mockup_type, sources, label in definitions
    )


def _select_page_records(manifest: VerifiedProductManifest) -> Tuple[ProductPageArtifact, ...]:
    selected = []
    groups = (
        manifest.pages[:3],
        tuple(page for page in manifest.pages if "print" in page.format_id)[:2],
        tuple(page for page in manifest.pages if "tablet" in page.format_id)[:1],
    )
    for group in groups:
        for page in group:
            if page.artifact_id not in {item.artifact_id for item in selected}:
                selected.append(page)
    if len(selected) > 6:
        raise ValueError("Marketing source selection exceeded its bounded page limit.")
    return tuple(selected)


def _page_source(page: ProductPageArtifact, input_root: str | Path) -> _Source:
    return _Source(
        artifact_id=page.artifact_id,
        canonical_artifact_id=page.artifact_id,
        sha256=page.sha256,
        canonical_page_sha256=page.sha256,
        page_number=page.page_number,
        media_type=page.media_type,
        content=confined_file_bytes(input_root, page.relative_path, expected_sha256=page.sha256),
        visible_text=page.visible_text,
    )


def _demo_source(demo: DemonstrationArtifact) -> _Source:
    content = demo.output_path.read_bytes()
    if sha256_bytes(content) != demo.output_sha256:
        raise ValueError("Demonstration file hash changed before mockup composition.")
    return _Source(
        artifact_id=demo.artifact_id,
        canonical_artifact_id=demo.source_artifact_id,
        sha256=demo.output_sha256,
        canonical_page_sha256=demo.source_sha256,
        page_number=demo.source_page_number,
        media_type="image/svg+xml",
        content=content,
        visible_text=demo.visible_text,
    )


def _write_mockup(
    destination: Path,
    mockup_type: str,
    sources: Sequence[_Source],
    label: str,
) -> MockupArtifact:
    if not sources:
        raise ValueError(f"Mockup '{mockup_type}' requires a verified source artifact.")
    placements = _placements(sources)
    fingerprint = sha256_bytes(
        (mockup_type + "|" + "|".join(item.sha256 for item in sources)).encode("utf-8")
    )
    metadata = " ".join(f'data-source-{index}-sha256="{source.sha256}"' for index, source in enumerate(sources, start=1))
    images = []
    for source, (x, y, width, height, rotation) in zip(sources, placements):
        uri = f"data:{source.media_type};base64,{base64.b64encode(source.content).decode('ascii')}"
        images.append(
            f'<g transform="rotate({rotation} {x + width / 2:.1f} {y + height / 2:.1f})">'
            f'<rect x="{x - 10}" y="{y - 10}" width="{width + 20}" height="{height + 20}" rx="18" fill="#ffffff" filter="url(#shadow)"/>'
            f'<image href="{uri}" x="{x}" y="{y}" width="{width}" height="{height}" preserveAspectRatio="xMidYMid meet"/>'
            '</g>'
        )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="900" viewBox="0 0 1200 900" {metadata} '
        f'data-composition-fingerprint="{fingerprint}">'
        '<defs><filter id="shadow"><feDropShadow dx="0" dy="16" stdDeviation="18" flood-opacity="0.22"/></filter></defs>'
        '<rect width="1200" height="900" fill="#e8edf3"/>'
        f'<text x="70" y="82" font-family="sans-serif" font-size="22" fill="#59657a">{html.escape(label)}</text>'
        f'<text x="70" y="132" font-family="sans-serif" font-size="36" font-weight="700" fill="#25324a">{html.escape(mockup_type.replace("_", " ").title())}</text>'
        f'{"".join(images)}'
        '</svg>'
    )
    content = svg.encode("utf-8")
    path = atomic_write(destination / f"{mockup_type}.svg", content)
    return MockupArtifact(
        artifact_id=f"mockup-{mockup_type.replace('_', '-')}",
        mockup_type=mockup_type,
        source_artifact_ids=tuple(item.artifact_id for item in sources),
        canonical_source_artifact_ids=tuple(item.canonical_artifact_id for item in sources),
        source_sha256s=tuple(item.sha256 for item in sources),
        canonical_page_sha256s=tuple(item.canonical_page_sha256 for item in sources),
        source_page_numbers=tuple(item.page_number for item in sources),
        visible_text=tuple(dict.fromkeys(text for item in sources for text in item.visible_text)),
        output_path=path,
        output_sha256=sha256_bytes(content),
        width=1200,
        height=900,
        composition_fingerprint=fingerprint,
    )


def _placements(sources: Iterable[_Source]) -> Tuple[Tuple[int, int, int, int, float], ...]:
    count = len(tuple(sources))
    if count == 1:
        return ((500, 160, 500, 650, 0.0),)
    if count == 2:
        return ((280, 185, 390, 560, -3.0), (650, 185, 390, 560, 3.0))
    return tuple((245 + index * 250, 210 - index * 18, 330, 500, -5.0 + index * 5.0) for index in range(count))
