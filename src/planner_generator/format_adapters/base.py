"""Immutable format contracts and semantic-preservation gate."""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple


FORMAT_ADAPTER_SCHEMA_VERSION = "1.0"
MAX_CONFIGURATION_BYTES = 1_048_576
MAX_ADAPTER_FILES = 32
MAX_CONTENT_FIELDS = 100
MAX_CONTENT_DEPTH = 8
MAX_STRING_CHARS = 4_096
_IDENTIFIER = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")
_VERSIONED_ADAPTER_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,118}\.v[1-9][0-9]{0,7}$")


@dataclass(frozen=True)
class PageDimensions:
    width: float
    height: float
    unit: str

    def __post_init__(self) -> None:
        width = _positive_number(self.width, "width", maximum=10_000)
        height = _positive_number(self.height, "height", maximum=10_000)
        if self.unit not in {"pt", "px"}:
            raise ValueError("Page dimension unit must be pt or px.")
        object.__setattr__(self, "width", width)
        object.__setattr__(self, "height", height)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "PageDimensions":
        _closed(data, ("width", "height", "unit"), "dimensions")
        return cls(data["width"], data["height"], data["unit"])

    def to_dict(self) -> Dict[str, Any]:
        return {"width": self.width, "height": self.height, "unit": self.unit}


@dataclass(frozen=True)
class PageMargins:
    top: float
    right: float
    bottom: float
    left: float

    def __post_init__(self) -> None:
        for field_name in ("top", "right", "bottom", "left"):
            object.__setattr__(
                self,
                field_name,
                _non_negative_number(
                    getattr(self, field_name), field_name, maximum=2_000
                ),
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "PageMargins":
        fields = ("top", "right", "bottom", "left")
        _closed(data, fields, "margins")
        return cls(**{field_name: data[field_name] for field_name in fields})

    def to_dict(self) -> Dict[str, float]:
        return {
            "top": self.top,
            "right": self.right,
            "bottom": self.bottom,
            "left": self.left,
        }


@dataclass(frozen=True)
class SemanticPage:
    page_role: str
    semantic_purpose: str
    core_content: Mapping[str, Any]
    required_sections: Tuple[str, ...]
    verified_capabilities: Tuple[str, ...]
    navigation_required: bool
    decorations: Tuple[str, ...]

    def __post_init__(self) -> None:
        _identifier(self.page_role, "page_role")
        purpose = _text(self.semantic_purpose, "semantic_purpose")
        content = _freeze_mapping(self.core_content)
        required = _identifier_tuple(self.required_sections, "required_sections")
        missing = sorted(set(required).difference(content))
        if missing:
            raise ValueError(
                "Semantic page required section(s) missing from core content: {}.".format(
                    ", ".join(missing)
                )
            )
        capabilities = _identifier_tuple(
            self.verified_capabilities,
            "verified_capabilities",
            allow_empty=True,
        )
        decorations = _identifier_tuple(
            self.decorations, "decorations", allow_empty=True
        )
        if not isinstance(self.navigation_required, bool):
            raise TypeError("navigation_required must be a boolean.")
        object.__setattr__(self, "semantic_purpose", purpose)
        object.__setattr__(self, "core_content", content)
        object.__setattr__(self, "required_sections", required)
        object.__setattr__(self, "verified_capabilities", capabilities)
        object.__setattr__(self, "decorations", decorations)

    @property
    def semantic_fingerprint(self) -> str:
        return _semantic_fingerprint(
            self.page_role,
            self.semantic_purpose,
            self.core_content,
            self.required_sections,
            self.verified_capabilities,
            self.navigation_required,
        )


@dataclass(frozen=True)
class AdaptedPage:
    adapter_id: str
    page_role: str
    semantic_purpose: str
    core_content: Mapping[str, Any]
    required_sections: Tuple[str, ...]
    verified_capabilities: Tuple[str, ...]
    navigation_required: bool
    source_semantic_fingerprint: str
    dimensions: PageDimensions
    margins: PageMargins
    grid_scale: float
    writing_area_scale: float
    text_scale: float
    header_footer_treatment: str
    tab_placement: str
    navigation_visible: bool
    print_safe_colors: bool
    annotation_spacing: float
    decorations: Tuple[str, ...]

    def __post_init__(self) -> None:
        _identifier(self.adapter_id, "adapter_id")
        if not _VERSIONED_ADAPTER_ID.fullmatch(self.adapter_id):
            raise ValueError("adapter_id must end with a numeric .v version.")
        _identifier(self.page_role, "page_role")
        if not isinstance(self.dimensions, PageDimensions):
            raise TypeError("dimensions must be PageDimensions.")
        if not isinstance(self.margins, PageMargins):
            raise TypeError("margins must be PageMargins.")
        for field_name in (
            "navigation_required",
            "navigation_visible",
            "print_safe_colors",
        ):
            if not isinstance(getattr(self, field_name), bool):
                raise TypeError("{} must be a boolean.".format(field_name))
        if self.navigation_required and not self.navigation_visible:
            raise ValueError("Adapted pages requiring navigation must keep it visible.")
        for field_name in (
            "grid_scale",
            "writing_area_scale",
            "text_scale",
            "annotation_spacing",
        ):
            object.__setattr__(
                self,
                field_name,
                _positive_number(getattr(self, field_name), field_name, maximum=4),
            )
        _identifier(self.header_footer_treatment, "header_footer_treatment")
        _identifier(self.tab_placement, "tab_placement")
        if not isinstance(self.source_semantic_fingerprint, str) or not re.fullmatch(
            r"[0-9a-f]{64}", self.source_semantic_fingerprint
        ):
            raise ValueError("source_semantic_fingerprint must be a SHA-256 digest.")
        object.__setattr__(
            self,
            "semantic_purpose",
            _text(self.semantic_purpose, "semantic_purpose"),
        )
        object.__setattr__(self, "core_content", _freeze_mapping(self.core_content))
        object.__setattr__(
            self,
            "required_sections",
            _identifier_tuple(self.required_sections, "required_sections"),
        )
        missing = sorted(set(self.required_sections).difference(self.core_content))
        if missing:
            raise ValueError(
                "Adapted page required section(s) missing from core content: {}.".format(
                    ", ".join(missing)
                )
            )
        object.__setattr__(
            self,
            "verified_capabilities",
            _identifier_tuple(
                self.verified_capabilities,
                "verified_capabilities",
                allow_empty=True,
            ),
        )
        object.__setattr__(
            self,
            "decorations",
            _identifier_tuple(self.decorations, "decorations", allow_empty=True),
        )
        computed = _semantic_fingerprint(
            self.page_role,
            self.semantic_purpose,
            self.core_content,
            self.required_sections,
            self.verified_capabilities,
            self.navigation_required,
        )
        if computed != self.source_semantic_fingerprint:
            raise ValueError("Format adaptation changed semantic page content.")

    @property
    def semantic_fingerprint(self) -> str:
        return self.source_semantic_fingerprint


@dataclass(frozen=True)
class FormatAdapter:
    schema_version: str
    adapter_id: str
    medium: str
    dimensions: PageDimensions
    margins: PageMargins
    grid_scale: float
    writing_area_scale: float
    header_footer_treatment: str
    tab_placement: str
    navigation_visible: bool
    print_safe_colors: bool
    annotation_spacing: float
    decoration_density: float
    text_scale_range: Tuple[float, float]
    strip_decorations: bool

    def __post_init__(self) -> None:
        if self.schema_version != FORMAT_ADAPTER_SCHEMA_VERSION:
            raise ValueError("Unsupported format adapter schema_version.")
        _identifier(self.adapter_id, "adapter_id")
        if not _VERSIONED_ADAPTER_ID.fullmatch(self.adapter_id):
            raise ValueError("adapter_id must end with a numeric .v version.")
        if self.medium not in {"print", "tablet", "low_ink"}:
            raise ValueError("Format adapter medium must be print, tablet, or low_ink.")
        if not isinstance(self.dimensions, PageDimensions):
            raise TypeError("dimensions must be PageDimensions.")
        if not isinstance(self.margins, PageMargins):
            raise TypeError("margins must be PageMargins.")
        if self.margins.left + self.margins.right >= self.dimensions.width:
            raise ValueError("Horizontal margins leave no page content area.")
        if self.margins.top + self.margins.bottom >= self.dimensions.height:
            raise ValueError("Vertical margins leave no page content area.")
        object.__setattr__(
            self,
            "grid_scale",
            _positive_number(self.grid_scale, "grid_scale", maximum=4),
        )
        object.__setattr__(
            self,
            "writing_area_scale",
            _positive_number(
                self.writing_area_scale, "writing_area_scale", maximum=4
            ),
        )
        object.__setattr__(
            self,
            "annotation_spacing",
            _positive_number(
                self.annotation_spacing, "annotation_spacing", maximum=4
            ),
        )
        object.__setattr__(
            self,
            "decoration_density",
            _ratio(self.decoration_density, "decoration_density"),
        )
        text_range = tuple(
            _positive_number(value, "text_scale_range", maximum=4)
            for value in self.text_scale_range
        )
        if len(text_range) != 2 or text_range[0] > text_range[1]:
            raise ValueError("text_scale_range must be an ascending pair.")
        object.__setattr__(self, "text_scale_range", text_range)
        for field_name in ("header_footer_treatment", "tab_placement"):
            _identifier(getattr(self, field_name), field_name)
        for field_name in (
            "navigation_visible",
            "print_safe_colors",
            "strip_decorations",
        ):
            if not isinstance(getattr(self, field_name), bool):
                raise TypeError("{} must be a boolean.".format(field_name))
        if self.strip_decorations and self.decoration_density != 0:
            raise ValueError("Adapters that strip decorations must use zero decoration density.")
        if self.medium == "low_ink" and (
            not self.strip_decorations
            or self.decoration_density != 0
            or not self.print_safe_colors
        ):
            raise ValueError(
                "Low-ink adapters must strip decorations and use print-safe colors."
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "FormatAdapter":
        fields = (
            "schema_version",
            "adapter_id",
            "medium",
            "dimensions",
            "margins",
            "grid_scale",
            "writing_area_scale",
            "header_footer_treatment",
            "tab_placement",
            "navigation_visible",
            "print_safe_colors",
            "annotation_spacing",
            "decoration_density",
            "text_scale_range",
            "strip_decorations",
        )
        _closed(data, fields, "format adapter")
        adapter = cls(
            schema_version=data["schema_version"],
            adapter_id=data["adapter_id"],
            medium=data["medium"],
            dimensions=PageDimensions.from_dict(data["dimensions"]),
            margins=PageMargins.from_dict(data["margins"]),
            grid_scale=data["grid_scale"],
            writing_area_scale=data["writing_area_scale"],
            header_footer_treatment=data["header_footer_treatment"],
            tab_placement=data["tab_placement"],
            navigation_visible=data["navigation_visible"],
            print_safe_colors=data["print_safe_colors"],
            annotation_spacing=data["annotation_spacing"],
            decoration_density=data["decoration_density"],
            text_scale_range=tuple(data["text_scale_range"]),
            strip_decorations=data["strip_decorations"],
        )
        _validate_known_adapter(adapter)
        return adapter

    @property
    def format_id(self) -> str:
        version_separator = self.adapter_id.rfind(".v")
        if version_separator <= 0 or not self.adapter_id[version_separator + 2 :].isdigit():
            raise ValueError("adapter_id must end with a numeric .v version.")
        return self.adapter_id[:version_separator]

    def adapt(self, page: SemanticPage) -> AdaptedPage:
        if not isinstance(page, SemanticPage):
            raise TypeError("page must be a SemanticPage.")
        if page.navigation_required and not self.navigation_visible:
            raise ValueError(
                "Semantic page requires visible navigation, but adapter '{}' hides it.".format(
                    self.adapter_id
                )
            )
        decorations = () if self.strip_decorations else page.decorations
        text_scale = (self.text_scale_range[0] + self.text_scale_range[1]) / 2
        return AdaptedPage(
            adapter_id=self.adapter_id,
            page_role=page.page_role,
            semantic_purpose=page.semantic_purpose,
            core_content=page.core_content,
            required_sections=page.required_sections,
            verified_capabilities=page.verified_capabilities,
            navigation_required=page.navigation_required,
            source_semantic_fingerprint=page.semantic_fingerprint,
            dimensions=self.dimensions,
            margins=self.margins,
            grid_scale=self.grid_scale,
            writing_area_scale=self.writing_area_scale,
            text_scale=text_scale,
            header_footer_treatment=self.header_footer_treatment,
            tab_placement=self.tab_placement,
            navigation_visible=self.navigation_visible,
            print_safe_colors=self.print_safe_colors,
            annotation_spacing=self.annotation_spacing,
            decorations=decorations,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "adapter_id": self.adapter_id,
            "medium": self.medium,
            "dimensions": self.dimensions.to_dict(),
            "margins": self.margins.to_dict(),
            "grid_scale": self.grid_scale,
            "writing_area_scale": self.writing_area_scale,
            "header_footer_treatment": self.header_footer_treatment,
            "tab_placement": self.tab_placement,
            "navigation_visible": self.navigation_visible,
            "print_safe_colors": self.print_safe_colors,
            "annotation_spacing": self.annotation_spacing,
            "decoration_density": self.decoration_density,
            "text_scale_range": list(self.text_scale_range),
            "strip_decorations": self.strip_decorations,
        }


@dataclass(frozen=True)
class FormatAdapterRegistry:
    adapters: Tuple[FormatAdapter, ...]

    def __post_init__(self) -> None:
        adapters = tuple(self.adapters)
        if not adapters:
            raise ValueError("Format adapter registry cannot be empty.")
        if any(not isinstance(adapter, FormatAdapter) for adapter in adapters):
            raise TypeError("Registry adapters must be FormatAdapter values.")
        identifiers = [adapter.adapter_id for adapter in adapters]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Format adapter IDs must be unique.")
        object.__setattr__(
            self,
            "adapters",
            tuple(sorted(adapters, key=lambda adapter: adapter.adapter_id)),
        )

    @property
    def adapter_ids(self) -> Tuple[str, ...]:
        return tuple(adapter.adapter_id for adapter in self.adapters)

    def get(self, adapter_id: str) -> Optional[FormatAdapter]:
        return next(
            (adapter for adapter in self.adapters if adapter.adapter_id == adapter_id),
            None,
        )

    def require(self, adapter_id: str) -> FormatAdapter:
        adapter = self.get(adapter_id)
        if adapter is None:
            raise KeyError("Unknown format adapter '{}'.".format(adapter_id))
        return adapter

    def require_for_format(self, format_id: str) -> FormatAdapter:
        matches = tuple(
            adapter for adapter in self.adapters if adapter.format_id == format_id
        )
        if not matches:
            raise KeyError("Unknown format '{}'.".format(format_id))
        if len(matches) != 1:
            raise ValueError(
                "Format '{}' has multiple adapter versions; pin an adapter ID.".format(
                    format_id
                )
            )
        return matches[0]


def load_format_adapter(path: str | Path) -> FormatAdapter:
    return FormatAdapter.from_dict(_load_bounded_json(path))


def load_format_adapter_registry(path: str | Path) -> FormatAdapterRegistry:
    directory = Path(path)
    if directory.is_symlink():
        raise ValueError("Format adapter registry path cannot be a symlink.")
    if not directory.is_dir():
        raise NotADirectoryError(directory)
    paths = tuple(sorted(directory.glob("*.json"), key=lambda item: item.name))
    if not paths:
        raise ValueError("Format adapter registry cannot be empty.")
    if len(paths) > MAX_ADAPTER_FILES:
        raise ValueError("Format adapter registry exceeds the file limit.")
    return FormatAdapterRegistry(tuple(load_format_adapter(path) for path in paths))


def _load_bounded_json(path: str | Path) -> Dict[str, Any]:
    source = Path(path)
    if source.is_symlink():
        raise ValueError("Format adapter paths cannot be symlinks.")
    if not source.is_file():
        raise FileNotFoundError(source)
    raw = source.read_bytes()
    if len(raw) > MAX_CONFIGURATION_BYTES:
        raise ValueError(
            "Format adapter exceeds the {}-byte limit.".format(
                MAX_CONFIGURATION_BYTES
            )
        )
    try:
        payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_reject_duplicates)
    except UnicodeDecodeError as exc:
        raise ValueError("Format adapter must be UTF-8 JSON.") from exc
    except json.JSONDecodeError as exc:
        raise ValueError("Format adapter must be valid JSON: {}".format(exc)) from exc
    if not isinstance(payload, dict):
        raise TypeError("Format adapter root must be a mapping.")
    _validate_json_shape(payload, depth=0)
    return payload


def _validate_known_adapter(adapter: FormatAdapter) -> None:
    if adapter.adapter_id == "us_letter_print.v1":
        from .us_letter import validate_us_letter

        validate_us_letter(adapter)
    elif adapter.adapter_id == "a4_print.v1":
        from .a4 import validate_a4

        validate_a4(adapter)
    elif adapter.adapter_id == "tablet_4_3.v1":
        from .tablet import validate_tablet_4_3

        validate_tablet_4_3(adapter)
    elif adapter.adapter_id == "low_ink.v1":
        from .low_ink import validate_low_ink

        validate_low_ink(adapter)


def _reject_duplicates(pairs: Sequence[Tuple[str, Any]]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key '{}'.".format(key))
        result[key] = value
    return result


def _validate_json_shape(value: Any, depth: int) -> None:
    if depth > MAX_CONTENT_DEPTH:
        raise ValueError("Format adapter exceeds the nesting limit.")
    if isinstance(value, str):
        if len(value) > MAX_STRING_CHARS:
            raise ValueError("Format adapter string exceeds the string limit.")
        return
    if isinstance(value, Mapping):
        if len(value) > MAX_CONTENT_FIELDS:
            raise ValueError("Format adapter mapping exceeds the collection limit.")
        for item in value.values():
            _validate_json_shape(item, depth + 1)
        return
    if isinstance(value, list):
        if len(value) > MAX_CONTENT_FIELDS:
            raise ValueError("Format adapter array exceeds the collection limit.")
        for item in value:
            _validate_json_shape(item, depth + 1)
        return
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Format adapter numbers must be finite.")


def _semantic_fingerprint(
    page_role: str,
    semantic_purpose: str,
    core_content: Mapping[str, Any],
    required_sections: Tuple[str, ...],
    verified_capabilities: Tuple[str, ...],
    navigation_required: bool,
) -> str:
    payload = {
        "core_content": _thaw(core_content),
        "navigation_required": navigation_required,
        "page_role": page_role,
        "required_sections": list(required_sections),
        "semantic_purpose": semantic_purpose,
        "verified_capabilities": list(verified_capabilities),
    }
    canonical = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _freeze_mapping(value: Mapping[str, Any]) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise TypeError("core_content must be a mapping.")
    if not value or len(value) > MAX_CONTENT_FIELDS:
        raise ValueError("core_content must contain 1 to {} fields.".format(MAX_CONTENT_FIELDS))
    result = {}
    for key, item in sorted(value.items()):
        _identifier(key, "core content field")
        result[key] = _freeze(item, depth=1)
    return MappingProxyType(result)


def _freeze(value: Any, depth: int) -> Any:
    if depth > MAX_CONTENT_DEPTH:
        raise ValueError("core_content exceeds the nesting limit.")
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        if len(value) > MAX_STRING_CHARS:
            raise ValueError("core_content string exceeds the string limit.")
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if not math.isfinite(float(value)):
            raise ValueError("core_content numbers must be finite.")
        return value
    if isinstance(value, Mapping):
        if len(value) > MAX_CONTENT_FIELDS:
            raise ValueError("core_content mapping exceeds the collection limit.")
        normalized_mapping = {}
        for key, item in sorted(value.items()):
            normalized_key = _text(key, "core content key")
            if normalized_key in normalized_mapping:
                raise ValueError("core_content contains a normalized key collision.")
            normalized_mapping[normalized_key] = _freeze(item, depth + 1)
        return MappingProxyType(normalized_mapping)
    if isinstance(value, (list, tuple)):
        if len(value) > MAX_CONTENT_FIELDS:
            raise ValueError("core_content array exceeds the collection limit.")
        return tuple(_freeze(item, depth + 1) for item in value)
    raise TypeError("core_content must contain only JSON-compatible values.")


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


def _closed(data: Mapping[str, Any], fields: Sequence[str], label: str) -> None:
    if not isinstance(data, Mapping):
        raise TypeError("{} must be a mapping.".format(label))
    expected = set(fields)
    missing = sorted(expected.difference(data))
    unknown = sorted(set(data).difference(expected))
    if missing:
        raise ValueError("{} is missing fields: {}.".format(label, ", ".join(missing)))
    if unknown:
        raise ValueError("{} has unknown fields: {}.".format(label, ", ".join(unknown)))


def _identifier(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError("{} must be a lowercase path-safe identifier.".format(field_name))
    return value


def _identifier_tuple(
    values: Sequence[object], field_name: str, *, allow_empty: bool = False
) -> Tuple[str, ...]:
    if isinstance(values, (str, bytes)):
        raise TypeError("{} must be an array.".format(field_name))
    normalized = tuple(_identifier(value, field_name) for value in values)
    if not normalized and not allow_empty:
        raise ValueError("{} cannot be empty.".format(field_name))
    if len(normalized) != len(set(normalized)):
        raise ValueError("{} cannot contain duplicates.".format(field_name))
    return normalized


def _text(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("{} must be a non-empty string.".format(field_name))
    normalized = value.strip()
    if len(normalized) > MAX_STRING_CHARS:
        raise ValueError("{} exceeds the string limit.".format(field_name))
    return normalized


def _positive_number(value: object, field_name: str, *, maximum: float) -> float:
    normalized = _non_negative_number(value, field_name, maximum=maximum)
    if normalized == 0:
        raise ValueError("{} must be greater than zero.".format(field_name))
    return normalized


def _non_negative_number(
    value: object, field_name: str, *, maximum: float
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("{} must be a number.".format(field_name))
    normalized = float(value)
    if not math.isfinite(normalized) or not 0 <= normalized <= maximum:
        raise ValueError("{} must be between zero and {}.".format(field_name, maximum))
    return normalized


def _ratio(value: object, field_name: str) -> float:
    normalized = _non_negative_number(value, field_name, maximum=1)
    return normalized
