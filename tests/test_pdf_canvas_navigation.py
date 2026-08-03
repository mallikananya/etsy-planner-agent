from types import SimpleNamespace

import pytest

from planner_generator.planner_specs.models import PageSpec
from planner_generator.rendering.page_renderer import render_pages_to_pdf
from planner_generator.rendering.pdf_canvas import PdfCanvas
from planner_generator.theme_engine.models import Theme


def test_pdf_canvas_serializes_internal_page_link(tmp_path):
    output = tmp_path / "linked.pdf"
    canvas = PdfCanvas(612, 792)
    canvas.text("Overview", 50, 700, 20, "#000000")
    canvas.add_internal_link(target_page_number=2, bounds=(50, 620, 180, 36), label="Open notes")
    canvas.add_page()
    canvas.text("Notes", 50, 700, 20, "#000000")

    canvas.write(output)

    payload = output.read_bytes()
    assert b"/Subtype /Link" in payload
    assert b"/Contents (Open notes)" in payload
    assert b"/Dest [4 0 R /Fit]" in payload


def test_pdf_canvas_rejects_link_to_unknown_page(tmp_path):
    canvas = PdfCanvas(612, 792)
    canvas.add_internal_link(target_page_number=2, bounds=(10, 10, 20, 20), label="Missing")

    with pytest.raises(ValueError, match="target page"):
        canvas.write(tmp_path / "bad.pdf")


def test_page_renderer_scales_normalized_navigation_bounds(tmp_path):
    output = tmp_path / "scaled-link.pdf"
    theme = Theme(
        id="fixture",
        name="Fixture",
        colors={},
        typography={},
        spacing={},
        strokes={},
    )
    pages = [
        PageSpec(id="overview", page_type="notes", title="Overview", subtitle="", sections=[]),
        PageSpec(id="notes", page_type="notes", title="Notes", subtitle="", sections=[]),
    ]
    link = SimpleNamespace(
        source_page_id="overview",
        target_page_id="notes",
        bounds=(0.72, 0.9, 0.2, 0.06),
        label="Open notes",
    )

    render_pages_to_pdf(pages, theme, "letter", output, navigation_links=[link])

    assert b"/Rect [440.64 712.80 563.04 760.32]" in output.read_bytes()
