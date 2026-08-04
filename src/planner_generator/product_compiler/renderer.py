from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Tuple

from planner_generator.artifacts.models import ArtifactProvenance, AssetRecord
from planner_generator.artifacts.store import ArtifactStore
from planner_generator.layout_engine.page_sizes import get_page_size
from planner_generator.planner_specs.models import PageSpec, SectionSpec
from planner_generator.rendering.page_renderer import render_pages_to_pdf
from planner_generator.rendering.pdf_to_png import pdf_to_png
from planner_generator.rendering.png_compositor import write_contact_sheet
from planner_generator.workflow.context import ResolvedProductContext


class CanonicalRenderError(RuntimeError):
    pass


class PdfRenderer(Protocol):
    def render(self, context: ResolvedProductContext, output_format, output_path: Path) -> None:
        ...


class Rasterizer(Protocol):
    def rasterize(
        self,
        source_pdf_path: Path,
        page_number: int,
        destination_png: Path,
        *,
        width: int,
        height: int,
    ) -> bool:
        ...


@dataclass(frozen=True)
class CanonicalRenderResult:
    assets: Tuple[AssetRecord, ...]
    contact_sheet_path: Path


class _CanonicalPdfRenderer:
    def render(self, context: ResolvedProductContext, output_format, output_path: Path) -> None:
        pages = tuple(_page_spec(page) for page in context.pages)
        render_pages_to_pdf(
            pages,
            context.theme,
            output_format.page_size_id,
            output_path,
            brand_name=context.identity.brand_name,
            navigation_links=context.navigation,
        )


class _CanonicalRasterizer:
    def rasterize(
        self,
        source_pdf_path: Path,
        page_number: int,
        destination_png: Path,
        *,
        width: int,
        height: int,
    ) -> bool:
        return pdf_to_png(
            source_pdf_path,
            destination_png,
            width=width,
            height=height,
            page_number=page_number,
        )


class CanonicalRenderCoordinator:
    """Render PDFs first, then exact-page rasters, then one review contact sheet."""

    def __init__(self, pdf_renderer: PdfRenderer | None = None, rasterizer: Rasterizer | None = None) -> None:
        self._pdf_renderer = pdf_renderer or _CanonicalPdfRenderer()
        self._rasterizer = rasterizer or _CanonicalRasterizer()

    def render(
        self,
        context: ResolvedProductContext,
        store: ArtifactStore,
    ) -> CanonicalRenderResult:
        assets = []
        pdf_assets = []
        for output_format in context.formats:
            expected_pdf_path = context.paths.pdf_path(output_format.format_id)
            pdf_relative_path = expected_pdf_path.relative_to(context.paths.run_root).as_posix()
            pdf_path = store.writable_path(pdf_relative_path)
            try:
                self._pdf_renderer.render(context, output_format, pdf_path)
            except Exception as exc:
                raise CanonicalRenderError(
                    "Failed to render canonical PDF for format '{}'.".format(output_format.format_id)
                ) from exc
            if not pdf_path.is_file() or pdf_path.stat().st_size == 0:
                raise CanonicalRenderError(
                    "Canonical PDF renderer produced no file for format '{}'.".format(output_format.format_id)
                )
            record = store.record_existing(
                asset_id="pdf-{}".format(output_format.format_id),
                kind="canonical_pdf",
                media_type="application/pdf",
                relative_path=pdf_relative_path,
                license="generated",
            )
            assets.append(record)
            pdf_assets.append((output_format, pdf_path, record))

        preview_paths = []
        for output_format, pdf_path, pdf_record in pdf_assets:
            page_size = get_page_size(output_format.page_size_id)
            width = 1200
            height = int(round(width * page_size.height / page_size.width))
            for page_number in range(1, len(context.pages) + 1):
                expected_preview_path = context.paths.preview_path(
                    output_format.format_id, page_number
                )
                preview_relative_path = expected_preview_path.relative_to(
                    context.paths.run_root
                ).as_posix()
                preview_path = store.writable_path(preview_relative_path)
                try:
                    succeeded = self._rasterizer.rasterize(
                        pdf_path,
                        page_number,
                        preview_path,
                        width=width,
                        height=height,
                    )
                except Exception as exc:
                    raise CanonicalRenderError(
                        "Failed to render canonical preview for {} page {}.".format(
                            output_format.format_id, page_number
                        )
                    ) from exc
                if not succeeded or not preview_path.is_file():
                    raise CanonicalRenderError(
                        "Failed to render canonical preview for {} page {}.".format(
                            output_format.format_id, page_number
                        )
                    )
                preview_record = store.record_existing(
                    asset_id="preview-{}-{:04d}".format(output_format.format_id, page_number),
                    kind="canonical_preview",
                    media_type="image/png",
                    relative_path=preview_relative_path,
                    license="generated",
                    provenance=ArtifactProvenance(
                        source_asset_id=pdf_record.asset_id,
                        source_sha256=pdf_record.sha256,
                        page_number=page_number,
                        derivation="exact_pdf_page_raster",
                    ),
                )
                assets.append(preview_record)
                preview_paths.append(preview_path)

        contact_relative_path = context.paths.minimal_contact_sheet_path.relative_to(
            context.paths.run_root
        ).as_posix()
        contact_sheet_path = store.writable_path(contact_relative_path)
        try:
            write_contact_sheet(preview_paths, contact_sheet_path)
        except Exception as exc:
            raise CanonicalRenderError("Failed to assemble the canonical preview contact sheet.") from exc
        contact_record = store.record_existing(
            asset_id="minimal-contact-sheet",
            kind="contact_sheet",
            media_type="image/png",
            relative_path=contact_relative_path,
            license="generated",
        )
        assets.append(contact_record)
        return CanonicalRenderResult(tuple(assets), contact_sheet_path)


def _page_spec(page) -> PageSpec:
    return PageSpec(
        id=page.page_id,
        page_type=page.page_type,
        title=page.title,
        subtitle=page.subtitle,
        sections=[
            SectionSpec(
                id=section.section_id,
                type=section.section_type,
                title=section.title,
                weight=1.0,
                fields=dict(section.fields),
            )
            for section in page.sections
        ],
        metadata=dict(page.metadata),
    )
