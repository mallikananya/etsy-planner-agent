from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from planner_generator.artifacts.hashing import sha256_file
from planner_generator.product_compiler import compile_product
from planner_generator.product_compiler.pipeline import _atomic_write
from planner_generator.product_compiler.renderer import CanonicalRenderCoordinator, CanonicalRenderError
from planner_generator.product_specification.loader import load_product_specification
from planner_generator.product_specification.models import ProductSpecification
from planner_generator.quality import RevisionDecision
from planner_generator.product_generation.previews import (
    SurrogatePreviewDisabledError,
    canonical_preview_paths,
    write_product_page_previews,
)
from planner_generator.rendering.png_compositor import Bitmap, write_png


ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/fixtures/product_specs/minimal_multiformat.json"
PNG_HEADER = b"\x89PNG\r\n\x1a\n"


class RecordingPdfRenderer:
    def __init__(self, fail_format: str | None = None) -> None:
        self.fail_format = fail_format
        self.calls = []

    def render(self, context, output_format, output_path: Path) -> None:
        self.calls.append((context, output_format, output_path))
        if output_format.format_id == self.fail_format:
            raise RuntimeError(f"failed {output_format.format_id}")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        links = ",".join(
            f"{link.source_page_id}->{link.target_page_id}" for link in context.navigation
        )
        output_path.write_bytes(
            f"%PDF-1.4\n{output_format.format_id}\npages={len(context.pages)}\nlinks={links}\n%%EOF\n".encode()
        )


class RecordingRasterizer:
    def __init__(self, fail_page: int | None = None) -> None:
        self.fail_page = fail_page
        self.calls = []

    def rasterize(
        self,
        source_pdf_path: Path,
        page_number: int,
        destination_png: Path,
        *,
        width: int,
        height: int,
    ) -> bool:
        self.calls.append((source_pdf_path, page_number, destination_png, width, height))
        if page_number == self.fail_page:
            return False
        write_png(Bitmap.solid(40, 50, (240 - page_number, 235, 230)), destination_png)
        return True


def _compile(tmp_path: Path, *, pdf_renderer=None, rasterizer=None):
    spec = load_product_specification(FIXTURE)
    coordinator = CanonicalRenderCoordinator(
        pdf_renderer=pdf_renderer or RecordingPdfRenderer(),
        rasterizer=rasterizer or RecordingRasterizer(),
    )
    return compile_product(spec, tmp_path, run_id="contract-run", coordinator=coordinator)


def test_compiler_renders_two_pages_in_two_formats_with_navigation(tmp_path):
    pdf_renderer = RecordingPdfRenderer()
    rasterizer = RecordingRasterizer()

    result = _compile(tmp_path, pdf_renderer=pdf_renderer, rasterizer=rasterizer)

    assert [call[1].format_id for call in pdf_renderer.calls] == ["a4", "us-letter"]
    assert all(len(call[0].pages) == 2 for call in pdf_renderer.calls)
    assert [(link.source_page_id, link.target_page_id) for link in result.context.navigation] == [
        ("overview", "notes")
    ]
    assert [(call[0].parent.name, call[1]) for call in rasterizer.calls] == [
        ("a4", 1),
        ("a4", 2),
        ("us-letter", 1),
        ("us-letter", 2),
    ]
    assert result.contact_sheet_path.exists()
    assert result.manifest_path.exists()
    assert result.context.product_id == "minimal-multiformat"
    assert result.context.product_name == "Minimal Multiformat Planner"
    assert result.context.output_root == tmp_path
    assert result.context.output_dir == result.context.paths.run_root


def test_preview_provenance_references_exact_pdf_hash_and_page(tmp_path):
    result = _compile(tmp_path)
    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    pdf_records = {item["asset_id"]: item for item in manifest["assets"] if item["kind"] == "canonical_pdf"}
    preview_records = [item for item in manifest["assets"] if item["kind"] == "canonical_preview"]

    assert len(pdf_records) == 2
    assert len(preview_records) == 4
    for preview in preview_records:
        provenance = preview["provenance"]
        pdf_record = pdf_records[provenance["source_asset_id"]]
        pdf_path = result.context.paths.run_root / pdf_record["relative_path"]
        assert provenance["source_sha256"] == pdf_record["sha256"] == sha256_file(pdf_path)
        assert provenance["page_number"] in {1, 2}


def test_requested_claims_have_current_hash_bound_evidence(tmp_path):
    result = _compile(tmp_path)
    records = {item.asset_id: item for item in result.artifact_manifest.assets}

    assert result.quality_report.decision is RevisionDecision.PASS
    assert len(result.claim_evidence) == 4
    for evidence in result.claim_evidence:
        assert evidence.spec_sha256 == result.context.specification_sha256
        assert evidence.product_revision == result.context.revision
        assert evidence.artifact_sha256 == records[evidence.artifact_id].sha256


def test_unevidenced_requested_claim_blocks_the_revision(tmp_path):
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    payload["requested_claim_ids"].append("digital_download")
    specification = ProductSpecification.from_dict(payload)
    coordinator = CanonicalRenderCoordinator(
        pdf_renderer=RecordingPdfRenderer(), rasterizer=RecordingRasterizer()
    )

    result = compile_product(
        specification,
        tmp_path,
        run_id="unevidenced-claim",
        coordinator=coordinator,
    )

    assert result.quality_report.decision is RevisionDecision.BLOCK
    failed = next(
        item
        for item in result.quality_report.results
        if item.policy_id == "claim-evidence-digital-download"
    )
    assert failed.passed is False
    assert failed.severity.value == "HARD"


def test_previews_are_rasterized_only_from_canonical_pdfs(tmp_path):
    pdf_renderer = RecordingPdfRenderer()
    rasterizer = RecordingRasterizer()

    _compile(tmp_path, pdf_renderer=pdf_renderer, rasterizer=rasterizer)

    rendered_pdfs = {call[2] for call in pdf_renderer.calls}
    assert {call[0] for call in rasterizer.calls} == rendered_pdfs


def test_pdf_render_failure_stops_the_job_before_rasterization(tmp_path):
    rasterizer = RecordingRasterizer()

    with pytest.raises(CanonicalRenderError, match="canonical PDF"):
        _compile(
            tmp_path,
            pdf_renderer=RecordingPdfRenderer(fail_format="us-letter"),
            rasterizer=rasterizer,
        )

    assert rasterizer.calls == []
    assert not list(tmp_path.rglob("artifact-manifest.json"))


def test_raster_failure_stops_the_job_without_publishing_manifest(tmp_path):
    rasterizer = RecordingRasterizer(fail_page=2)

    with pytest.raises(CanonicalRenderError, match="canonical preview"):
        _compile(tmp_path, rasterizer=rasterizer)

    assert len(rasterizer.calls) == 2
    assert not list(tmp_path.rglob("artifact-manifest.json"))
    assert not list(tmp_path.rglob("minimal-contact-sheet.png"))


def test_surrogate_product_preview_generation_is_disabled(tmp_path):
    with pytest.raises(SurrogatePreviewDisabledError, match="canonical PDF"):
        write_product_page_previews(tmp_path, object(), [])


def test_legacy_preview_consumer_can_only_resolve_existing_canonical_records(tmp_path):
    preview = tmp_path / "canonical/previews/a4/page-0001.png"
    write_png(Bitmap.solid(20, 20, (255, 255, 255)), preview)
    records = [
        SimpleNamespace(
            kind="canonical_preview",
            relative_path="canonical/previews/a4/page-0001.png",
        ),
        SimpleNamespace(kind="canonical_pdf", relative_path="canonical/pdf/a4/product.pdf"),
    ]

    assert canonical_preview_paths(records, tmp_path) == [preview]

    with pytest.raises(FileNotFoundError, match="Canonical preview is missing"):
        canonical_preview_paths(
            [SimpleNamespace(kind="canonical_preview", relative_path="canonical/previews/missing.png")],
            tmp_path,
        )
    with pytest.raises(ValueError, match="escapes canonical run root"):
        canonical_preview_paths(
            [SimpleNamespace(kind="canonical_preview", relative_path="../outside.png")],
            tmp_path,
        )


def test_quality_report_atomic_write_does_not_follow_predictable_temp_symlink(tmp_path):
    destination = tmp_path / "quality-report.json"
    outside = tmp_path / "outside.json"
    outside.write_bytes(b"unchanged")
    (tmp_path / ".quality-report.json.tmp").symlink_to(outside)

    _atomic_write(destination, b"quality")

    assert destination.read_bytes() == b"quality"
    assert outside.read_bytes() == b"unchanged"
