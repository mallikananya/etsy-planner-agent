from __future__ import annotations

import math
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import List, Sequence, Tuple


RGB = Tuple[int, int, int]


@dataclass
class Bitmap:
    width: int
    height: int
    pixels: bytearray

    @classmethod
    def solid(cls, width: int, height: int, color: RGB) -> "Bitmap":
        return cls(width, height, bytearray(color * (width * height)))

    def paste(self, other: "Bitmap", x: int, y: int) -> None:
        for row in range(other.height):
            target_y = y + row
            if target_y < 0 or target_y >= self.height:
                continue
            source_start = row * other.width * 3
            target_start = (target_y * self.width + x) * 3
            target_end = target_start + other.width * 3
            if target_start < 0 or target_end > len(self.pixels):
                raise ValueError("Bitmap paste exceeds contact-sheet bounds.")
            self.pixels[target_start:target_end] = other.pixels[
                source_start : source_start + other.width * 3
            ]


def write_contact_sheet(image_paths: Sequence[Path], output_path: Path) -> Path:
    if not image_paths:
        raise ValueError("A contact sheet requires at least one canonical preview.")
    columns = min(2, len(image_paths))
    rows = int(math.ceil(len(image_paths) / columns))
    thumb_width, thumb_height = 306, 396
    margin, gutter, header = 36, 24, 54
    width = margin * 2 + columns * thumb_width + (columns - 1) * gutter
    height = margin * 2 + header + rows * thumb_height + (rows - 1) * gutter
    canvas = Bitmap.solid(width, height, (246, 242, 236))
    _fill_rect(canvas, 0, 0, width, 18, (180, 139, 120))
    for index, path in enumerate(image_paths):
        preview = resize_to_fit(read_png(path), thumb_width, thumb_height, (255, 255, 255))
        column = index % columns
        row = index // columns
        x = margin + column * (thumb_width + gutter)
        y = margin + header + row * (thumb_height + gutter)
        _fill_rect(canvas, x + 6, y + 6, thumb_width, thumb_height, (202, 194, 184))
        canvas.paste(preview, x, y)
    write_png(canvas, output_path)
    return output_path


def read_png(path: Path) -> Bitmap:
    data = Path(path).read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Not a PNG file: {}".format(path))
    width = height = bit_depth = color_type = 0
    idat_parts: List[bytes] = []
    offset = 8
    while offset < len(data):
        length = struct.unpack(">I", data[offset : offset + 4])[0]
        kind = data[offset + 4 : offset + 8]
        payload = data[offset + 8 : offset + 8 + length]
        offset += 12 + length
        if kind == b"IHDR":
            width, height, bit_depth, color_type, _, _, interlace = struct.unpack(
                ">IIBBBBB", payload
            )
            if bit_depth != 8 or interlace != 0 or color_type not in {2, 6}:
                raise ValueError("Unsupported PNG format for contact sheet: {}".format(path))
        elif kind == b"IDAT":
            idat_parts.append(payload)
        elif kind == b"IEND":
            break
    channels = 4 if color_type == 6 else 3
    stride = width * channels
    raw = zlib.decompress(b"".join(idat_parts))
    rows: List[bytearray] = []
    source_offset = 0
    previous = bytearray(stride)
    for _ in range(height):
        filter_type = raw[source_offset]
        source_offset += 1
        row = bytearray(raw[source_offset : source_offset + stride])
        source_offset += stride
        _unfilter(row, previous, channels, filter_type)
        rows.append(row)
        previous = row
    pixels = bytearray()
    for row in rows:
        if channels == 3:
            pixels.extend(row)
            continue
        for index in range(0, len(row), 4):
            alpha = row[index + 3]
            pixels.extend(
                (
                    (row[index] * alpha + 255 * (255 - alpha)) // 255,
                    (row[index + 1] * alpha + 255 * (255 - alpha)) // 255,
                    (row[index + 2] * alpha + 255 * (255 - alpha)) // 255,
                )
            )
    return Bitmap(width, height, pixels)


def resize_to_fit(image: Bitmap, width: int, height: int, background: RGB) -> Bitmap:
    scale = min(width / image.width, height / image.height)
    target_width = max(1, int(round(image.width * scale)))
    target_height = max(1, int(round(image.height * scale)))
    resized = Bitmap.solid(width, height, background)
    offset_x = (width - target_width) // 2
    offset_y = (height - target_height) // 2
    for y in range(target_height):
        source_y = min(image.height - 1, int(y / scale))
        for x in range(target_width):
            source_x = min(image.width - 1, int(x / scale))
            source_offset = (source_y * image.width + source_x) * 3
            target_offset = ((offset_y + y) * width + offset_x + x) * 3
            resized.pixels[target_offset : target_offset + 3] = image.pixels[
                source_offset : source_offset + 3
            ]
    return resized


def write_png(image: Bitmap, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    stride = image.width * 3
    raw = b"".join(
        b"\x00" + bytes(image.pixels[row * stride : (row + 1) * stride])
        for row in range(image.height)
    )
    path.write_bytes(
        b"".join(
            (
                b"\x89PNG\r\n\x1a\n",
                _chunk(b"IHDR", struct.pack(">IIBBBBB", image.width, image.height, 8, 2, 0, 0, 0)),
                _chunk(b"IDAT", zlib.compress(raw, level=9)),
                _chunk(b"IEND", b""),
            )
        )
    )


def _unfilter(row: bytearray, previous: bytearray, bytes_per_pixel: int, filter_type: int) -> None:
    for index in range(len(row)):
        left = row[index - bytes_per_pixel] if index >= bytes_per_pixel else 0
        up = previous[index]
        up_left = previous[index - bytes_per_pixel] if index >= bytes_per_pixel else 0
        if filter_type == 1:
            row[index] = (row[index] + left) & 0xFF
        elif filter_type == 2:
            row[index] = (row[index] + up) & 0xFF
        elif filter_type == 3:
            row[index] = (row[index] + ((left + up) // 2)) & 0xFF
        elif filter_type == 4:
            row[index] = (row[index] + _paeth(left, up, up_left)) & 0xFF
        elif filter_type != 0:
            raise ValueError("Unsupported PNG filter: {}".format(filter_type))


def _paeth(left: int, up: int, up_left: int) -> int:
    estimate = left + up - up_left
    distances = (abs(estimate - left), abs(estimate - up), abs(estimate - up_left))
    if distances[0] <= distances[1] and distances[0] <= distances[2]:
        return left
    if distances[1] <= distances[2]:
        return up
    return up_left


def _fill_rect(image: Bitmap, x: int, y: int, width: int, height: int, color: RGB) -> None:
    for row in range(max(0, y), min(image.height, y + height)):
        for column in range(max(0, x), min(image.width, x + width)):
            offset = (row * image.width + column) * 3
            image.pixels[offset : offset + 3] = bytes(color)


def _chunk(kind: bytes, data: bytes) -> bytes:
    checksum = zlib.crc32(kind + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)
