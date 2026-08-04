from pathlib import Path

import pytest

from planner_generator.rendering import html_to_png


def test_html_render_failure_is_fatal(monkeypatch, tmp_path: Path) -> None:
    html_path = tmp_path / "source.html"
    html_path.write_text("<p>fixture</p>", encoding="utf-8")

    def fail(*_args) -> None:
        raise RuntimeError("browser failed")

    monkeypatch.setattr(html_to_png, "_render_with_playwright", fail)

    with pytest.raises(html_to_png.HtmlToPngRenderError, match="Failed to render"):
        html_to_png.render_html_to_png(html_path, tmp_path / "result.png", 100, 100)


def test_html_render_requires_a_nonempty_output(monkeypatch, tmp_path: Path) -> None:
    html_path = tmp_path / "source.html"
    html_path.write_text("<p>fixture</p>", encoding="utf-8")

    monkeypatch.setattr(html_to_png, "_render_with_playwright", lambda *_args: None)

    with pytest.raises(html_to_png.HtmlToPngRenderError, match="produced no raster"):
        html_to_png.render_html_to_png(html_path, tmp_path / "result.png", 100, 100)


def test_html_render_reports_success_for_a_nonempty_output(monkeypatch, tmp_path: Path) -> None:
    html_path = tmp_path / "source.html"
    html_path.write_text("<p>fixture</p>", encoding="utf-8")
    output_path = tmp_path / "result.png"

    monkeypatch.setattr(
        html_to_png,
        "_render_with_playwright",
        lambda *_args: output_path.write_bytes(b"png"),
    )

    assert html_to_png.render_html_to_png(html_path, output_path, 100, 100) is True
