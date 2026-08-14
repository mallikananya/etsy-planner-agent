from __future__ import annotations

import json
import base64
import binascii
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from .io import confined_file_bytes
from .io import sha256_bytes
from .models import VerifiedProductManifest


MAX_MANIFEST_BYTES = 5 * 1024 * 1024
MAX_TOTAL_PAGE_BYTES = 128 * 1024 * 1024
MAX_NESTED_IMAGE_BYTES = 8 * 1024 * 1024
_FORBIDDEN_SVG_TAGS = {"script", "style", "foreignObject", "iframe", "object", "embed"}
_URL_FUNCTION = re.compile(r"url\((.*?)\)", re.IGNORECASE)
_SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)


@dataclass(frozen=True)
class LoadedVerifiedProduct:
    manifest: VerifiedProductManifest
    source_sha256: str


def load_verified_product_manifest(path: str | Path) -> VerifiedProductManifest:
    return load_verified_product(path).manifest


def load_verified_product(path: str | Path) -> LoadedVerifiedProduct:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise ValueError("Verified product manifest must be a regular non-symlink file.")
    if source.stat().st_size > MAX_MANIFEST_BYTES:
        raise ValueError("Verified product manifest exceeds the byte limit.")
    try:
        source_bytes = source.read_bytes()
        payload = json.loads(source_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Verified product manifest must be valid UTF-8 JSON.") from exc
    manifest = VerifiedProductManifest.from_dict(payload)
    total_page_bytes = 0
    for page in manifest.pages:
        content = confined_file_bytes(source.parent, page.relative_path, expected_sha256=page.sha256)
        total_page_bytes += len(content)
        if total_page_bytes > MAX_TOTAL_PAGE_BYTES:
            raise ValueError("Verified product pages exceed the aggregate marketing byte limit.")
        if page.media_type == "image/svg+xml":
            visible_nodes = _validate_safe_svg(content, depth=0)
            if any(
                not any(text in visible for visible in visible_nodes)
                for text in page.visible_text
            ):
                raise ValueError(
                    f"Verified page '{page.artifact_id}' visible_text ledger disagrees with its SVG."
                )
        elif not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError(f"Verified page '{page.artifact_id}' is not a PNG.")
    return LoadedVerifiedProduct(manifest=manifest, source_sha256=sha256_bytes(source_bytes))


def _validate_safe_svg(content: bytes, *, depth: int) -> tuple[str, ...]:
    if depth > 2:
        raise ValueError("Verified SVG nesting exceeds the safe depth limit.")
    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        raise ValueError("Verified SVG page is not well-formed XML.") from exc
    for element in root.iter():
        local_name = element.tag.rsplit("}", 1)[-1]
        if local_name in _FORBIDDEN_SVG_TAGS:
            raise ValueError(f"Verified SVG contains forbidden element '{local_name}'.")
        for name, value in element.attrib.items():
            attribute = name.rsplit("}", 1)[-1].lower()
            normalized = value.strip().lower()
            if attribute.startswith("on"):
                raise ValueError("Verified SVG cannot contain event handlers.")
            if attribute == "style":
                raise ValueError("Verified SVG cannot contain inline CSS.")
            for target in _URL_FUNCTION.findall(normalized):
                if not target.strip().strip("'\"").startswith("#"):
                    raise ValueError("Verified SVG cannot load CSS URL resources.")
            if "http://" in normalized or "https://" in normalized or normalized.startswith("//"):
                raise ValueError("Verified SVG cannot load external resources.")
            if attribute in {"href", "src"}:
                if normalized.startswith("#"):
                    continue
                if normalized.startswith("data:"):
                    _validate_data_image(value, depth=depth)
                    continue
                raise ValueError("Verified SVG cannot load external resources.")
            if _SCHEME.match(normalized):
                raise ValueError("Verified SVG cannot contain URI schemes in attributes.")
    return tuple(_visible_svg_text(root))


def _validate_data_image(value: str, *, depth: int) -> None:
    header, separator, encoded = value.partition(",")
    if not separator or ";base64" not in header.lower():
        raise ValueError("Verified SVG data images must use bounded base64 encoding.")
    media_type = header[5:].split(";", 1)[0].lower()
    try:
        content = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Verified SVG contains an invalid data image.") from exc
    if len(content) > MAX_NESTED_IMAGE_BYTES:
        raise ValueError("Verified SVG nested image exceeds the byte limit.")
    if media_type == "image/png":
        if not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Verified SVG nested PNG has an invalid signature.")
        return
    if media_type == "image/svg+xml":
        _validate_safe_svg(content, depth=depth + 1)
        return
    raise ValueError("Verified SVG data images must be PNG or recursively safe SVG.")


def _visible_svg_text(root: ET.Element) -> list[str]:
    visible = []

    def hidden_state(element: ET.Element, inherited: bool) -> bool:
        attributes = {
            name.rsplit("}", 1)[-1].lower(): value.strip().lower()
            for name, value in element.attrib.items()
        }
        return inherited or (
            attributes.get("display") == "none"
            or attributes.get("visibility") in {"hidden", "collapse"}
            or attributes.get("opacity") in {"0", "0.0"}
            or attributes.get("font-size") in {"0", "0px", "0pt"}
        )

    def text_content(element: ET.Element, hidden: bool) -> str:
        hidden_here = hidden_state(element, hidden)
        pieces = [] if hidden_here or element.text is None else [element.text]
        for child in element:
            child_hidden = hidden_state(child, hidden_here)
            if not child_hidden:
                pieces.append(text_content(child, hidden_here))
            if not hidden_here and child.tail:
                pieces.append(child.tail)
        return "".join(pieces)

    def visit(element: ET.Element, hidden: bool) -> None:
        hidden_here = hidden_state(element, hidden)
        local_name = element.tag.rsplit("}", 1)[-1]
        if local_name == "text" and not hidden_here:
            normalized = " ".join(text_content(element, hidden).split())
            if normalized:
                visible.append(normalized)
            return
        for child in element:
            visit(child, hidden_here)

    visit(root, False)
    return visible
