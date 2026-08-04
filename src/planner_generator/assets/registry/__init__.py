from __future__ import annotations

import json
import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping, Optional, Tuple

from planner_generator.assets.models import AssetDecision, AssetRecord, UsageScope
from planner_generator.assets.licensing import MAX_ASSET_BYTES, validate_png_bytes
from planner_generator.assets.policy import AssetGateError, evaluate_asset


REGISTRY_SCHEMA_VERSION = "1.0"
MAX_REGISTRY_BYTES = 5 * 1024 * 1024


@dataclass(frozen=True)
class AssetRegistry:
    records: Tuple[AssetRecord, ...] = ()

    def __post_init__(self) -> None:
        records = tuple(self.records)
        if any(not isinstance(item, AssetRecord) for item in records):
            raise TypeError("Asset registry records must be AssetRecord values.")
        asset_ids = [item.asset_id for item in records]
        if len(set(asset_ids)) != len(asset_ids):
            duplicates = sorted(
                item for item in set(asset_ids) if asset_ids.count(item) > 1
            )
            raise ValueError("Duplicate asset_id: {}".format(", ".join(duplicates)))
        object.__setattr__(self, "records", tuple(sorted(records, key=lambda item: item.asset_id)))

    @property
    def asset_ids(self) -> Tuple[str, ...]:
        return tuple(item.asset_id for item in self.records)

    def register(self, record: AssetRecord) -> "AssetRegistry":
        if not isinstance(record, AssetRecord):
            raise TypeError("record must be an AssetRecord.")
        if record.asset_id in self.asset_ids:
            raise ValueError("Duplicate asset_id: {}".format(record.asset_id))
        return AssetRegistry((*self.records, record))

    def get(self, asset_id: str) -> Optional[AssetRecord]:
        return next((item for item in self.records if item.asset_id == asset_id), None)

    def require_approved(
        self,
        asset_id: str,
        scope: UsageScope,
        *,
        file_path: Optional[Path] = None,
    ) -> AssetRecord:
        usage_scope = UsageScope(scope)
        record = self.get(asset_id)
        if record is None:
            raise AssetGateError("Asset '{}' is not registered.".format(asset_id))
        result = evaluate_asset(record, usage_scope, file_path=file_path)
        if result.decision is not AssetDecision.APPROVED:
            raise AssetGateError(
                "Asset '{}' is not approved for {} ({}): {}".format(
                    asset_id,
                    usage_scope.value,
                    result.decision.value.lower(),
                    " ".join(result.reasons),
                )
            )
        return record

    def require_approved_bytes(
        self,
        asset_id: str,
        scope: UsageScope,
        *,
        asset_root: str | Path,
    ) -> Tuple[AssetRecord, bytes]:
        """Return exact approved bytes while rejecting root escapes and symlinks."""

        record = self.require_approved(asset_id, scope)
        content = read_confined_asset_bytes(
            asset_root,
            record.relative_path,
            max_bytes=MAX_ASSET_BYTES,
        )
        if len(content) != record.size_bytes:
            raise AssetGateError(
                "Asset '{}' file size does not match its record.".format(asset_id)
            )
        try:
            validate_png_bytes(content)
        except (TypeError, ValueError) as error:
            raise AssetGateError(
                "Asset '{}' is not a valid bounded PNG.".format(asset_id)
            ) from error
        if hashlib.sha256(content).hexdigest() != record.content_sha256:
            raise AssetGateError(
                "Asset '{}' file hash does not match its record.".format(asset_id)
            )
        return record, content

    def attribution_notices(
        self,
        asset_ids: Iterable[str],
        scope: UsageScope,
    ) -> Tuple[str, ...]:
        notices = []
        for asset_id in asset_ids:
            record = self.require_approved(asset_id, scope)
            result = evaluate_asset(record, scope)
            if result.attribution_notice and result.attribution_notice not in notices:
                notices.append(result.attribution_notice)
        return tuple(notices)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AssetRegistry":
        if not isinstance(data, Mapping):
            raise TypeError("asset registry must be a mapping.")
        expected = {"schema_version", "assets"}
        if set(data) != expected:
            raise ValueError("Asset registry must contain only schema_version and assets.")
        if data["schema_version"] != REGISTRY_SCHEMA_VERSION:
            raise ValueError("Unsupported asset registry schema_version.")
        assets = data["assets"]
        if not isinstance(assets, (list, tuple)):
            raise TypeError("Asset registry assets must be an array.")
        return cls(tuple(AssetRecord.from_dict(item) for item in assets))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": REGISTRY_SCHEMA_VERSION,
            "assets": [item.to_dict() for item in self.records],
        }


def load_asset_registry(path: str | Path) -> AssetRegistry:
    source = Path(path)
    if source.is_symlink():
        raise ValueError("Asset registry path cannot be a symlink.")
    if not source.is_file():
        raise FileNotFoundError(source)
    if source.stat().st_size > MAX_REGISTRY_BYTES:
        raise ValueError("Asset registry exceeds the maximum allowed size.")
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Asset registry must contain valid UTF-8 JSON.") from exc
    return AssetRegistry.from_dict(payload)


def write_asset_registry(registry: AssetRegistry, path: str | Path) -> Path:
    if not isinstance(registry, AssetRegistry):
        raise TypeError("registry must be an AssetRegistry.")
    destination = Path(path)
    _reject_symlink_components(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    _reject_symlink_components(destination)
    payload = (
        json.dumps(
            registry.to_dict(),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=".{}-".format(destination.name),
        suffix=".tmp",
        dir=str(destination.parent),
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        if destination.is_symlink():
            raise ValueError("Asset registry destination cannot be a symlink.")
        os.replace(str(temporary), str(destination))
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return destination


def validate_asset_registry(registry: AssetRegistry) -> None:
    """Verify that every persisted decision matches the reject-by-default policy."""

    if not isinstance(registry, AssetRegistry):
        raise TypeError("registry must be an AssetRegistry.")
    for record in registry.records:
        if not record.permitted_scopes:
            raise ValueError(
                "Asset '{}' must declare at least one permitted usage scope.".format(
                    record.asset_id
                )
            )
        for scope in record.permitted_scopes:
            result = evaluate_asset(record, scope)
            if result.decision is not record.decision:
                raise ValueError(
                    "Asset '{}' persists {} but policy returns {} for {}: {}".format(
                        record.asset_id,
                        record.decision.value,
                        result.decision.value,
                        scope.value,
                        " ".join(result.reasons),
                    )
                )


def _reject_symlink_components(path: Path) -> None:
    current = path
    while True:
        if current.is_symlink():
            raise ValueError("Asset registry paths cannot contain symlinks.")
        if current == current.parent:
            break
        current = current.parent


def read_confined_asset_bytes(
    asset_root: str | Path,
    relative_path: str,
    *,
    max_bytes: int,
) -> bytes:
    """Read a bounded file only when every asset-relative component is real."""

    root = Path(asset_root)
    if root.is_symlink() or not root.is_dir():
        raise AssetGateError("Asset root must be an existing non-symlink directory.")
    trusted_root = root.resolve()
    candidate = root
    for component in Path(relative_path).parts:
        candidate = candidate / component
        if candidate.is_symlink():
            raise AssetGateError("Registered asset path cannot contain symlinks.")
    try:
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(trusted_root)
    except (FileNotFoundError, ValueError) as error:
        raise AssetGateError("Registered asset path escapes or is missing from its root.") from error
    if not resolved.is_file():
        raise AssetGateError("Registered asset path is not a regular file.")
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(str(candidate), flags)
    try:
        size_bytes = os.fstat(descriptor).st_size
        if size_bytes > max_bytes:
            raise AssetGateError("Registered asset exceeds the selected byte limit.")
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            content = handle.read(max_bytes + 1)
        if len(content) > max_bytes:
            raise AssetGateError("Registered asset exceeds the selected byte limit.")
        return content
    finally:
        os.close(descriptor)


__all__ = (
    "AssetRegistry",
    "load_asset_registry",
    "read_confined_asset_bytes",
    "validate_asset_registry",
    "write_asset_registry",
)
