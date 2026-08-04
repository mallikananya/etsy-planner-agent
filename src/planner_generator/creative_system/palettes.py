"""Collection palette contracts with objective contrast validation."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, Mapping, Sequence, Tuple

from .validation import require_closed_fields


_HEX_COLOR = re.compile(r"^#[0-9A-F]{6}$")
MIN_TEXT_CONTRAST_RATIO = 4.5


@dataclass(frozen=True)
class ColorPalette:
    primary: Tuple[str, ...]
    secondary: Tuple[str, ...]
    accents: Tuple[str, ...]
    neutrals: Tuple[str, ...]
    contrast_pairs: Tuple[Tuple[str, str], ...]
    prohibited_combinations: Tuple[Tuple[str, str], ...]

    def __post_init__(self) -> None:
        for field_name in ("primary", "secondary", "accents", "neutrals"):
            colors = _color_tuple(getattr(self, field_name), field_name)
            if not colors:
                raise ValueError("{} colors cannot be empty.".format(field_name))
            object.__setattr__(self, field_name, colors)
        all_colors = set(self.all_colors)
        contrast = _pair_tuple(self.contrast_pairs, "contrast_pairs")
        if not contrast:
            raise ValueError("contrast_pairs cannot be empty.")
        prohibited = _pair_tuple(
            self.prohibited_combinations, "prohibited_combinations"
        )
        for pair in (*contrast, *prohibited):
            if not set(pair).issubset(all_colors):
                raise ValueError("Palette pairs must reference declared colors.")
        for foreground, background in contrast:
            ratio = contrast_ratio(foreground, background)
            if ratio < MIN_TEXT_CONTRAST_RATIO:
                raise ValueError(
                    "Palette contrast ratio {:.2f} is below {:.1f}.".format(
                        ratio, MIN_TEXT_CONTRAST_RATIO
                    )
                )
        overlap = {frozenset(pair) for pair in contrast}.intersection(
            frozenset(pair) for pair in prohibited
        )
        if overlap:
            raise ValueError("A contrast pair cannot also be prohibited.")
        object.__setattr__(self, "contrast_pairs", contrast)
        object.__setattr__(self, "prohibited_combinations", prohibited)

    @property
    def all_colors(self) -> Tuple[str, ...]:
        return (*self.primary, *self.secondary, *self.accents, *self.neutrals)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ColorPalette":
        fields = (
            "primary",
            "secondary",
            "accents",
            "neutrals",
            "contrast_pairs",
            "prohibited_combinations",
        )
        require_closed_fields(data, fields, "palette")
        return cls(
            primary=tuple(data["primary"]),
            secondary=tuple(data["secondary"]),
            accents=tuple(data["accents"]),
            neutrals=tuple(data["neutrals"]),
            contrast_pairs=tuple(tuple(pair) for pair in data["contrast_pairs"]),
            prohibited_combinations=tuple(
                tuple(pair) for pair in data["prohibited_combinations"]
            ),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "primary": list(self.primary),
            "secondary": list(self.secondary),
            "accents": list(self.accents),
            "neutrals": list(self.neutrals),
            "contrast_pairs": [list(pair) for pair in self.contrast_pairs],
            "prohibited_combinations": [
                list(pair) for pair in self.prohibited_combinations
            ],
        }


def contrast_ratio(first: str, second: str) -> float:
    lighter, darker = sorted(
        (_relative_luminance(first), _relative_luminance(second)), reverse=True
    )
    return (lighter + 0.05) / (darker + 0.05)


def _color_tuple(values: Sequence[object], field_name: str) -> Tuple[str, ...]:
    if isinstance(values, (str, bytes)):
        raise TypeError("{} must be an array.".format(field_name))
    colors = tuple(_color(value) for value in values)
    if len(colors) != len(set(colors)):
        raise ValueError("{} cannot contain duplicate colors.".format(field_name))
    return colors


def _pair_tuple(
    values: Sequence[Sequence[object]], field_name: str
) -> Tuple[Tuple[str, str], ...]:
    pairs = []
    for value in values:
        if isinstance(value, (str, bytes)) or len(value) != 2:
            raise ValueError("{} entries must contain two colors.".format(field_name))
        pair = (_color(value[0]), _color(value[1]))
        if pair[0] == pair[1]:
            raise ValueError("Palette pairs must contain distinct colors.")
        pairs.append(pair)
    if len({frozenset(pair) for pair in pairs}) != len(pairs):
        raise ValueError("{} cannot contain duplicate pairs.".format(field_name))
    return tuple(pairs)


def _color(value: object) -> str:
    if not isinstance(value, str) or not _HEX_COLOR.fullmatch(value):
        raise ValueError("Colors must use uppercase six-digit hex color values.")
    return value


def _relative_luminance(color: str) -> float:
    normalized = _color(color)
    channels = [int(normalized[index : index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [
        channel / 12.92
        if channel <= 0.04045
        else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
