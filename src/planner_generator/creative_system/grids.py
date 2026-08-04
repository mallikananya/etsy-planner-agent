"""Reusable composition-grid contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Mapping, Tuple

from .validation import require_closed_fields, require_identifier


@dataclass(frozen=True)
class GridDefinition:
    grid_id: str
    columns: int
    gutter_ratio: float
    baseline_pt: float
    margin_ratios: Tuple[float, float, float, float]

    def __post_init__(self) -> None:
        require_identifier(self.grid_id, "grid_id")
        if isinstance(self.columns, bool) or not isinstance(self.columns, int):
            raise TypeError("Grid columns must be an integer.")
        if not 1 <= self.columns <= 24:
            raise ValueError("Grid columns must be between 1 and 24.")
        gutter = _ratio(self.gutter_ratio, "gutter_ratio", maximum=0.5)
        baseline = _number(self.baseline_pt, "baseline_pt")
        if not 1 <= baseline <= 36:
            raise ValueError("baseline_pt must be between 1 and 36.")
        margins = tuple(
            _ratio(value, "margin_ratios", maximum=0.25)
            for value in self.margin_ratios
        )
        if len(margins) != 4:
            raise ValueError("margin_ratios must contain top, right, bottom, and left.")
        object.__setattr__(self, "gutter_ratio", gutter)
        object.__setattr__(self, "baseline_pt", baseline)
        object.__setattr__(self, "margin_ratios", margins)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "GridDefinition":
        fields = (
            "grid_id",
            "columns",
            "gutter_ratio",
            "baseline_pt",
            "margin_ratios",
        )
        require_closed_fields(data, fields, "grid")
        return cls(
            grid_id=data["grid_id"],
            columns=data["columns"],
            gutter_ratio=data["gutter_ratio"],
            baseline_pt=data["baseline_pt"],
            margin_ratios=tuple(data["margin_ratios"]),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "grid_id": self.grid_id,
            "columns": self.columns,
            "gutter_ratio": self.gutter_ratio,
            "baseline_pt": self.baseline_pt,
            "margin_ratios": list(self.margin_ratios),
        }


def _number(value: object, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("{} must be a number.".format(field_name))
    return float(value)


def _ratio(value: object, field_name: str, *, maximum: float) -> float:
    normalized = _number(value, field_name)
    if not 0 <= normalized <= maximum:
        raise ValueError("{} must be between 0 and {}.".format(field_name, maximum))
    return normalized
