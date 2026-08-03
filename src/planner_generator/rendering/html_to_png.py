from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


class HtmlToPngRenderError(RuntimeError):
    """Raised when an HTML render cannot produce the requested canonical raster."""


def render_html_to_png(html_path: Path, png_path: Path, width: int, height: int) -> bool:
    """Screenshot HTML at exact dimensions, failing if no raster is produced."""
    try:
        _render_with_playwright(html_path, png_path, width, height)
    except Exception as exc:
        raise HtmlToPngRenderError(f"Failed to render HTML raster: {html_path}") from exc
    if not png_path.is_file() or png_path.stat().st_size == 0:
        raise HtmlToPngRenderError(f"HTML renderer produced no raster: {png_path}")
    return True


def _render_with_playwright(html_path: Path, png_path: Path, width: int, height: int) -> None:
    png_path.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        if not _ensure_chromium_available(playwright.chromium.executable_path):
            raise RuntimeError("Chromium is unavailable.")
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page(
                viewport={"width": width, "height": height},
                device_scale_factor=2,
            )
            page.goto(html_path.resolve().as_uri(), wait_until="networkidle")
            page.screenshot(
                path=str(png_path),
                full_page=True,
                clip={"x": 0, "y": 0, "width": width, "height": height},
                scale="css",
            )
        finally:
            browser.close()


def _ensure_chromium_available(playwright_browser_path: str) -> bool:
    if shutil.which("chromium") is not None:
        return True

    browser_path = Path(playwright_browser_path)
    if browser_path.exists():
        return True

    result = subprocess.run(
        [sys.executable, "-m", "playwright", "install", "chromium"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return result.returncode == 0 and (browser_path.exists() or shutil.which("chromium") is not None)
