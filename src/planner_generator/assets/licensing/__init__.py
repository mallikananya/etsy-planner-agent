"""License evidence and bounded technical validation helpers."""

from __future__ import annotations

import struct

from planner_generator.assets.models import LicenseEvidence

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_IEND = b"\x00\x00\x00\x00IEND\xaeB\x60\x82"
MAX_IMAGE_DIMENSION = 8192
MAX_ASSET_BYTES = 25 * 1024 * 1024


def validate_png_bytes(content: bytes) -> tuple[int, int]:
    """Validate the bounded structural facts needed before PNG registration."""

    if not isinstance(content, bytes):
        raise TypeError("PNG content must be immutable bytes.")
    if len(content) < 45 or not content.startswith(PNG_SIGNATURE):
        raise ValueError("Asset content is not a structurally valid PNG.")
    if content[12:16] != b"IHDR":
        raise ValueError("PNG content is missing its IHDR chunk.")
    width, height = struct.unpack(">II", content[16:24])
    if width < 1 or height < 1:
        raise ValueError("PNG dimensions must be positive.")
    if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
        raise ValueError("PNG dimensions exceed the Phase 2 safety limit.")
    if PNG_IEND not in content[-20:]:
        raise ValueError("PNG content is missing its terminal IEND chunk.")
    return width, height


__all__ = (
    "LicenseEvidence",
    "MAX_ASSET_BYTES",
    "MAX_IMAGE_DIMENSION",
    "validate_png_bytes",
)
