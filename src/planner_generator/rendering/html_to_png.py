from __future__ import annotations

from pathlib import Path

from playwright.sync_api import sync_playwright


def render_html_to_png(html_path: Path, png_path: Path, width: int, height: int) -> bool:
    """Screenshot html_path to png_path at exact pixel dimensions.
    Returns True on success, False on failure.
    Uses playwright sync API with headless Chromium.
    Sets viewport to width x height, device_scale_factor=2 for retina sharpness,
    then saves a full-page screenshot cropped to exactly width x height.
    Never raises — catches all exceptions and returns False.
    """
    try:
        png_path.parent.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as playwright:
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
        return png_path.exists()
    except Exception:
        return False
