"""Append-only, redacted operation journal for resumable Etsy releases."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Mapping, Sequence, Tuple

from planner_generator.campaign.io import atomic_write
from planner_generator.product_specification.validation import validate_identifier, validate_sha256


SENSITIVE_KEY_PARTS = ("access_token", "refresh_token", "api_key", "authorization", "password", "secret")
BEARER_PATTERN = re.compile(r"(?i)bearer\s+[a-z0-9._~+\-/=]+")


class RetryableEtsyError(RuntimeError):
    """Temporary Etsy or transport failure that may be retried within policy."""


class UncertainEtsyWriteError(RuntimeError):
    """A write may have reached Etsy and must be reconciled before another attempt."""


class RetryableSubmissionError(RuntimeError):
    """The current invocation stopped safely and can resume from its journal."""


class BlockedSubmissionError(RuntimeError):
    """A non-retryable release or remote failure blocked the submission."""


def redact_sensitive(value: Any, *, secret_values: Sequence[str] = ()) -> Any:
    """Return a recursively redacted copy without mutating the source value."""

    secrets = tuple(item for item in secret_values if isinstance(item, str) and item)
    if isinstance(value, Mapping):
        result = {}
        for key, item in value.items():
            key_text = str(key)
            if any(part in key_text.lower() for part in SENSITIVE_KEY_PARTS):
                result[key_text] = "[REDACTED]"
            else:
                result[key_text] = redact_sensitive(item, secret_values=secrets)
        return result
    if isinstance(value, list):
        return [redact_sensitive(item, secret_values=secrets) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_sensitive(item, secret_values=secrets) for item in value)
    if isinstance(value, str):
        redacted = BEARER_PATTERN.sub("Bearer [REDACTED]", value)
        for secret in secrets:
            redacted = redacted.replace(secret, "[REDACTED]")
        return redacted
    return value


@dataclass(frozen=True)
class OperationRecord:
    operation_id: str
    release_id: str
    release_sha256: str
    operation_type: str
    artifact_hash: str | None
    attempt: int
    status: str
    remote_id: str | None
    recorded_at: str
    error: str | None = None

    def __post_init__(self) -> None:
        validate_identifier(self.release_id, "release_id")
        validate_sha256(self.release_sha256, "release_sha256")
        if self.status not in {"PENDING", "IN_PROGRESS", "SUCCEEDED", "RETRYABLE_FAILURE", "BLOCKED"}:
            raise ValueError("Unsupported operation status.")
        if self.attempt < 1:
            raise ValueError("Operation attempt must be positive.")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "operation_id": self.operation_id,
            "release_id": self.release_id,
            "release_sha256": self.release_sha256,
            "operation_type": self.operation_type,
            "artifact_hash": self.artifact_hash,
            "attempt": self.attempt,
            "status": self.status,
            "remote_id": self.remote_id,
            "recorded_at": self.recorded_at,
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "OperationRecord":
        return cls(
            operation_id=str(data["operation_id"]),
            release_id=str(data["release_id"]),
            release_sha256=str(data["release_sha256"]),
            operation_type=str(data["operation_type"]),
            artifact_hash=str(data["artifact_hash"]) if data.get("artifact_hash") is not None else None,
            attempt=int(data["attempt"]),
            status=str(data["status"]),
            remote_id=str(data["remote_id"]) if data.get("remote_id") is not None else None,
            recorded_at=str(data["recorded_at"]),
            error=str(data["error"]) if data.get("error") is not None else None,
        )


class OperationJournal:
    """Exact-path append-only operation history plus immutable final receipts."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        if self.path.exists() and self.path.is_symlink():
            raise ValueError("Operation journal cannot be a symlink.")

    @property
    def events(self) -> Tuple[OperationRecord, ...]:
        payload = self._load()
        return tuple(OperationRecord.from_dict(item) for item in payload["events"])

    def operations_for(self, release_id: str) -> Tuple[OperationRecord, ...]:
        latest: Dict[str, OperationRecord] = {}
        for event in self.events:
            if event.release_id == release_id:
                latest[event.operation_id] = event
        return tuple(sorted(latest.values(), key=lambda item: item.operation_id))

    def latest(self, operation_id_value: str) -> OperationRecord | None:
        matching = tuple(item for item in self.events if item.operation_id == operation_id_value)
        return matching[-1] if matching else None

    def record(
        self,
        *,
        operation_id_value: str,
        release_id: str,
        release_sha256: str,
        operation_type: str,
        artifact_hash: str | None,
        attempt: int,
        status: str,
        remote_id: str | int | None = None,
        error: object | None = None,
        recorded_at: str | None = None,
    ) -> OperationRecord:
        record = OperationRecord(
            operation_id=operation_id_value,
            release_id=release_id,
            release_sha256=release_sha256,
            operation_type=operation_type,
            artifact_hash=artifact_hash,
            attempt=attempt,
            status=status,
            remote_id=str(remote_id) if remote_id is not None else None,
            recorded_at=recorded_at or _utc_now(),
            error=str(redact_sensitive(str(error))) if error is not None else None,
        )
        payload = self._load()
        payload["events"] = [*payload["events"], record.to_dict()]
        self._write(payload)
        return record

    def save_receipt(self, release_id: str, receipt: Mapping[str, Any]) -> None:
        payload = self._load()
        receipts = dict(payload["receipts"])
        existing = receipts.get(release_id)
        clean = redact_sensitive(dict(receipt))
        if existing is not None and existing != clean:
            raise ValueError("A different immutable receipt already exists for this release.")
        receipts[release_id] = clean
        payload["receipts"] = receipts
        self._write(payload)

    def receipt_for(self, release_id: str) -> Mapping[str, Any] | None:
        receipt = self._load()["receipts"].get(release_id)
        return dict(receipt) if receipt is not None else None

    def save_publication(self, release_id: str, receipt: Mapping[str, Any]) -> None:
        payload = self._load()
        publications = dict(payload["publications"])
        existing = publications.get(release_id)
        clean = redact_sensitive(dict(receipt))
        if existing is not None and existing != clean:
            raise ValueError("A different immutable publication receipt already exists for this release.")
        publications[release_id] = clean
        payload["publications"] = publications
        self._write(payload)

    def publication_for(self, release_id: str) -> Mapping[str, Any] | None:
        receipt = self._load()["publications"].get(release_id)
        return dict(receipt) if receipt is not None else None

    def _load(self) -> Dict[str, Any]:
        if not self.path.exists():
            return {
                "schema_version": "1.0",
                "events": [],
                "receipts": {},
                "publications": {},
            }
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("Operation journal is unreadable.") from exc
        if (
            set(payload) != {"schema_version", "events", "receipts", "publications"}
            or payload["schema_version"] != "1.0"
        ):
            raise ValueError("Unsupported or malformed operation journal.")
        if (
            not isinstance(payload["events"], list)
            or not isinstance(payload["receipts"], dict)
            or not isinstance(payload["publications"], dict)
        ):
            raise ValueError("Malformed operation journal collections.")
        return payload

    def _write(self, payload: Mapping[str, Any]) -> None:
        content = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
        atomic_write(self.path, content)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
