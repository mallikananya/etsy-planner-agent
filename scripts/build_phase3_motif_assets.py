"""Build the three deterministic, code-owned Phase 3 motif PNGs and registry."""

from __future__ import annotations

import struct
import zlib
from dataclasses import replace
from pathlib import Path

from planner_generator.assets.acquisition import AssetAcquisitionService
from planner_generator.assets.generation import (
    CodeAssetGenerationRequest,
    generate_code_visual,
)
from planner_generator.assets.models import UsageScope, VisualPurpose
from planner_generator.assets.registry import AssetRegistry, write_asset_registry


ROOT = Path(__file__).resolve().parents[1]
ASSET_ROOT = ROOT / "assets" / "approved"
REGISTRY_PATH = ROOT / "specs" / "assets" / "registry.json"


class MotifGenerator:
    def __init__(self, palette: tuple[tuple[int, int, int], ...], pattern: str) -> None:
        self._palette = palette
        self._pattern = pattern

    def generate(self) -> bytes:
        width = height = 48
        rows = []
        for y in range(height):
            pixels = bytearray()
            for x in range(width):
                index = _palette_index(self._pattern, x, y, len(self._palette))
                pixels.extend((*self._palette[index], 255))
            rows.append(b"\x00" + bytes(pixels))
        return _png(width, height, b"".join(rows))


def main() -> None:
    definitions = (
        (
            "asset.motif.academic-lines.v1",
            "phase3-academic-lines",
            "dated-navigable-planner-sample",
            ((27, 51, 89), (239, 201, 120), (248, 246, 239)),
            "lines",
        ),
        (
            "asset.motif.business-grid.v1",
            "phase3-business-grid",
            "guided-workbook-sample",
            ((16, 61, 59), (208, 226, 220), (248, 250, 249)),
            "grid",
        ),
        (
            "asset.motif.home-arch.v1",
            "phase3-home-arch",
            "tracker-and-log-sample",
            ((117, 71, 55), (220, 175, 140), (249, 242, 232)),
            "arch",
        ),
    )
    registry = AssetRegistry()
    service = AssetAcquisitionService(ASSET_ROOT)
    for asset_id, generator_id, product_id, palette, pattern in definitions:
        generated = generate_code_visual(
            CodeAssetGenerationRequest(
                asset_id=asset_id,
                generator_id=generator_id,
                generator_version="1.0.0",
                generated_on="2026-08-03",
                visual_purpose=VisualPurpose.ORNAMENT,
                allowed_usage=(
                    UsageScope.PRODUCT_EMBEDDED,
                    UsageScope.MARKETING_ONLY,
                ),
            ),
            MotifGenerator(palette, pattern),
        )
        record = replace(generated.record, products_using=(product_id,))
        service.acquire(record, generated.content)
        registry = registry.register(record)
    write_asset_registry(registry, REGISTRY_PATH)


def _palette_index(pattern: str, x: int, y: int, count: int) -> int:
    if pattern == "lines":
        return 0 if (x + 2 * y) % 17 < 2 else (1 if (x - y) % 23 < 2 else 2)
    if pattern == "grid":
        return 0 if x % 12 == 0 or y % 12 == 0 else (1 if (x + y) % 8 < 2 else 2)
    distance = (x - 24) ** 2 + (y - 27) ** 2
    return 0 if 270 < distance < 380 and y < 30 else (1 if y > 34 else 2)


def _png(width: int, height: int, rows: bytes) -> bytes:
    signature = b"\x89PNG\r\n\x1a\n"
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return signature + _chunk(b"IHDR", header) + _chunk(
        b"IDAT", zlib.compress(rows, 9)
    ) + _chunk(b"IEND", b"")


def _chunk(kind: bytes, payload: bytes) -> bytes:
    checksum = zlib.crc32(kind + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", checksum)


if __name__ == "__main__":
    main()
