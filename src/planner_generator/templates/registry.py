"""Bounded, deterministic loading and lookup for page-template manifests."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Dict, Mapping, Optional, Sequence, Tuple, Union

from .models import TEMPLATE_SCHEMA_VERSION, TemplateManifest, TemplateMaturity

if TYPE_CHECKING:
    from .compatibility import CompatibilityRequest


MAX_TEMPLATE_COUNT = 128
MAX_INDEX_BYTES = 256 * 1024
MAX_MANIFEST_BYTES = 512 * 1024
MAX_REGISTRY_BYTES = 8 * 1024 * 1024


def _reject_non_finite(value: str) -> None:
    raise ValueError("Template JSON contains non-finite constant '{}'.".format(value))


def _reject_duplicate_keys(pairs: Sequence[Tuple[str, Any]]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key '{}'.".format(key))
        result[key] = value
    return result


@dataclass(frozen=True)
class TemplateRegistry:
    templates: Tuple[TemplateManifest, ...]

    def __post_init__(self) -> None:
        templates = tuple(self.templates)
        if any(not isinstance(item, TemplateManifest) for item in templates):
            raise TypeError("Template registry entries must be TemplateManifest values.")
        template_ids = tuple(item.template_id for item in templates)
        if len(template_ids) != len(set(template_ids)):
            duplicates = sorted(
                item for item in set(template_ids) if template_ids.count(item) > 1
            )
            raise ValueError("Duplicate template_id: {}".format(", ".join(duplicates)))
        if len(templates) > MAX_TEMPLATE_COUNT:
            raise ValueError(
                "Template registry supports at most {} manifests.".format(
                    MAX_TEMPLATE_COUNT
                )
            )
        object.__setattr__(
            self, "templates", tuple(sorted(templates, key=lambda item: item.template_id))
        )

    @property
    def template_ids(self) -> Tuple[str, ...]:
        return tuple(item.template_id for item in self.templates)

    @property
    def production_templates(self) -> Tuple[TemplateManifest, ...]:
        return tuple(
            item
            for item in self.templates
            if item.maturity is TemplateMaturity.PRODUCTION
        )

    @property
    def sha256(self) -> str:
        payload = json.dumps(
            [item.to_dict() for item in self.templates],
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def get(self, template_id: str) -> Optional[TemplateManifest]:
        return next(
            (item for item in self.templates if item.template_id == template_id), None
        )

    def require(self, template_id: str) -> TemplateManifest:
        manifest = self.get(template_id)
        if manifest is None:
            raise KeyError("Unknown template_id '{}'.".format(template_id))
        return manifest

    def for_page_role(self, page_role: str) -> Tuple[TemplateManifest, ...]:
        return tuple(item for item in self.templates if item.page_role == page_role)

    def register(self, manifest: TemplateManifest) -> "TemplateRegistry":
        if not isinstance(manifest, TemplateManifest):
            raise TypeError("manifest must be a TemplateManifest.")
        return TemplateRegistry(self.templates + (manifest,))

    def compatible(
        self, request: "CompatibilityRequest"
    ) -> Tuple[TemplateManifest, ...]:
        """Filter in canonical registry order using the pure compatibility gate."""

        from .compatibility import CompatibilityRequest, evaluate_compatibility

        if not isinstance(request, CompatibilityRequest):
            raise TypeError("request must be a CompatibilityRequest.")
        return tuple(
            manifest
            for manifest in self.templates
            if evaluate_compatibility(manifest, request).compatible
        )

    @classmethod
    def from_directory(cls, root: Union[str, Path]) -> "TemplateRegistry":
        return load_template_registry(root)


def load_template_registry(root: Union[str, Path]) -> TemplateRegistry:
    """Load the closed manifest index and all confined page-family JSON files."""

    template_root = Path(root)
    _reject_symlink_path(template_root)
    if not template_root.is_dir():
        raise FileNotFoundError(template_root)
    index_path = template_root / "manifests" / "registry.json"
    index = _load_json_mapping(index_path, MAX_INDEX_BYTES, "template registry index")
    if set(index) != {"schema_version", "manifests"}:
        raise ValueError(
            "Template registry index must contain only schema_version and manifests."
        )
    if index["schema_version"] != TEMPLATE_SCHEMA_VERSION:
        raise ValueError("Unsupported template registry schema_version.")
    manifest_paths = index["manifests"]
    if not isinstance(manifest_paths, list):
        raise TypeError("Template registry manifests must be an array.")
    if not manifest_paths or len(manifest_paths) > MAX_TEMPLATE_COUNT:
        raise ValueError(
            "Template registry must list between 1 and {} manifests.".format(
                MAX_TEMPLATE_COUNT
            )
        )
    if any(not isinstance(item, str) for item in manifest_paths):
        raise TypeError("Template registry manifest paths must be strings.")
    if len(manifest_paths) != len(set(manifest_paths)):
        raise ValueError("Template registry manifest paths must be unique.")

    manifests = []
    total_bytes = index_path.stat().st_size
    for raw_path in manifest_paths:
        relative = _validated_manifest_path(raw_path)
        path = template_root.joinpath(*relative.parts)
        payload = _load_json_mapping(path, MAX_MANIFEST_BYTES, "template manifest")
        total_bytes += path.stat().st_size
        if total_bytes > MAX_REGISTRY_BYTES:
            raise ValueError("Template registry exceeds the aggregate byte limit.")
        manifests.append(TemplateManifest.from_dict(payload))
    return TemplateRegistry(tuple(manifests))


def _validated_manifest_path(value: Any) -> PurePosixPath:
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError(
            "Template manifest paths must be POSIX paths under page_families."
        )
    path = PurePosixPath(value)
    if (
        path.is_absolute()
        or not path.parts
        or path.parts[0] != "page_families"
        or any(part in {"", ".", ".."} for part in path.parts)
        or path.suffix != ".json"
    ):
        raise ValueError(
            "Template manifest paths must be JSON files under page_families."
        )
    return path


def _load_json_mapping(path: Path, byte_limit: int, label: str) -> Mapping[str, Any]:
    _reject_symlink_path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    size = path.stat().st_size
    if size > byte_limit:
        raise ValueError("{} exceeds its byte limit.".format(label.capitalize()))
    try:
        payload = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_non_finite,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as error:
        raise ValueError("{} must contain valid UTF-8 JSON.".format(label)) from error
    if not isinstance(payload, Mapping):
        raise TypeError("{} root must be an object.".format(label.capitalize()))
    return payload


def _reject_symlink_path(path: Path) -> None:
    current = path
    while True:
        if current.is_symlink():
            raise ValueError("Template registry paths cannot contain symlinks.")
        if current == current.parent:
            return
        current = current.parent


__all__ = ("TemplateRegistry", "load_template_registry")
