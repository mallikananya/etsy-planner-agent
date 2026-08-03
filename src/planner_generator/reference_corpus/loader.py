"""Safe data-driven loader for the YAML reference corpus."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .errors import ReferenceValidationError
from .models import ReferenceCorpus


MAX_SOURCE_FILE_BYTES = 1_048_576
MAX_YAML_NESTING = 12
MAX_COLLECTION_ITEMS = 1_000
MAX_SCALAR_CHARS = 16_384


@dataclass(frozen=True)
class _Line:
    indent: int
    content: str
    number: int


def load_reference_corpus(path: Path) -> ReferenceCorpus:
    """Load a corpus from a safe, dependency-free YAML subset.

    The supported subset covers mappings, lists, quoted/plain scalars, booleans,
    nulls, numbers, and JSON-style inline lists/maps. YAML tags, anchors, aliases,
    merge keys, tabs, and multi-line executable extensions are rejected.
    """

    source_path = Path(path)
    try:
        raw = source_path.read_bytes()
    except (OSError, UnicodeError) as error:
        raise ReferenceValidationError(
            f"Unable to read reference corpus '{source_path}': {error}"
        ) from error
    if len(raw) > MAX_SOURCE_FILE_BYTES:
        raise ReferenceValidationError(
            f"Reference corpus exceeds the {MAX_SOURCE_FILE_BYTES}-byte limit"
        )
    try:
        text = raw.decode("utf-8")
    except UnicodeError as error:
        raise ReferenceValidationError(
            f"Unable to decode reference corpus '{source_path}' as UTF-8"
        ) from error
    data = _parse_safe_yaml(text)
    if not isinstance(data, dict):
        raise ReferenceValidationError("Reference corpus root must be a mapping")
    return ReferenceCorpus.from_dict(data)


def _parse_safe_yaml(text: str) -> Any:
    stripped = text.lstrip()
    if stripped.startswith("{") or stripped.startswith("["):
        try:
            value = json.loads(text, object_pairs_hook=_reject_duplicate_json_keys)
        except (json.JSONDecodeError, RecursionError) as error:
            raise ReferenceValidationError(f"Invalid JSON-compatible YAML: {error}") from error
        _validate_loaded_shape(value)
        return value

    lines = _tokenize(text)
    if not lines:
        raise ReferenceValidationError("Reference corpus file is empty")
    value, next_index = _parse_block(lines, 0, lines[0].indent)
    if next_index != len(lines):
        line = lines[next_index]
        raise ReferenceValidationError(f"Unexpected content on line {line.number}")
    _validate_loaded_shape(value)
    return value


def _reject_duplicate_json_keys(pairs: Sequence[Tuple[str, Any]]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ReferenceValidationError(f"Duplicate JSON key '{key}'")
        result[key] = value
    return result


def _tokenize(text: str) -> Tuple[_Line, ...]:
    tokens: List[_Line] = []
    for number, raw_line in enumerate(text.splitlines(), start=1):
        if "\t" in raw_line:
            raise ReferenceValidationError(f"Tabs are not supported on line {number}")
        without_comment = _strip_inline_comment(raw_line).rstrip()
        if not without_comment.strip():
            continue
        indent = len(without_comment) - len(without_comment.lstrip(" "))
        if indent % 2:
            raise ReferenceValidationError(
                f"Indentation must use multiples of two spaces on line {number}"
            )
        if indent // 2 > MAX_YAML_NESTING:
            raise ReferenceValidationError(
                f"YAML nesting exceeds the {MAX_YAML_NESTING}-level limit on line {number}"
            )
        if len(without_comment.strip()) > MAX_SCALAR_CHARS:
            raise ReferenceValidationError(
                f"YAML line exceeds the {MAX_SCALAR_CHARS}-character limit on line {number}"
            )
        tokens.append(_Line(indent, without_comment.strip(), number))
    return tuple(tokens)


def _strip_inline_comment(line: str) -> str:
    quote: Optional[str] = None
    escaped = False
    for index, character in enumerate(line):
        if escaped:
            escaped = False
            continue
        if character == "\\" and quote == '"':
            escaped = True
            continue
        if character in {'"', "'"}:
            if quote == character:
                quote = None
            elif quote is None:
                quote = character
            continue
        if character == "#" and quote is None and (
            index == 0 or line[index - 1].isspace()
        ):
            return line[:index]
    if quote is not None:
        raise ReferenceValidationError("Unterminated quoted scalar")
    return line


def _parse_block(lines: Sequence[_Line], index: int, indent: int) -> Tuple[Any, int]:
    if index >= len(lines) or lines[index].indent != indent:
        raise ReferenceValidationError("Invalid YAML indentation")
    if lines[index].content.startswith("-"):
        return _parse_sequence(lines, index, indent)
    return _parse_mapping(lines, index, indent)


def _parse_mapping(
    lines: Sequence[_Line], index: int, indent: int
) -> Tuple[Dict[str, Any], int]:
    result: Dict[str, Any] = {}
    while index < len(lines):
        line = lines[index]
        if line.indent < indent:
            break
        if line.indent > indent:
            raise ReferenceValidationError(f"Unexpected indentation on line {line.number}")
        if line.content.startswith("-"):
            break
        key, raw_value = _split_mapping_entry(line)
        if key in result:
            raise ReferenceValidationError(f"Duplicate key '{key}' on line {line.number}")
        index += 1
        if raw_value:
            result[key] = _parse_scalar(raw_value, line.number)
            continue
        if index >= len(lines) or lines[index].indent <= indent:
            raise ReferenceValidationError(f"Missing nested value for '{key}' on line {line.number}")
        child_indent = lines[index].indent
        result[key], index = _parse_block(lines, index, child_indent)
    return result, index


def _parse_sequence(
    lines: Sequence[_Line], index: int, indent: int
) -> Tuple[List[Any], int]:
    result: List[Any] = []
    while index < len(lines):
        line = lines[index]
        if line.indent < indent:
            break
        if line.indent != indent or not line.content.startswith("-"):
            break
        raw_item = line.content[1:].strip()
        if not raw_item:
            index += 1
            if index >= len(lines) or lines[index].indent <= indent:
                raise ReferenceValidationError(f"Missing list item on line {line.number}")
            item, index = _parse_block(lines, index, lines[index].indent)
            result.append(item)
            continue
        if _looks_like_mapping(raw_item):
            key, raw_value = _split_mapping_entry(
                _Line(line.indent, raw_item, line.number)
            )
            item_mapping: Dict[str, Any] = {}
            if raw_value:
                item_mapping[key] = _parse_scalar(raw_value, line.number)
                index += 1
            else:
                index += 1
                if index >= len(lines) or lines[index].indent <= indent:
                    raise ReferenceValidationError(
                        f"Missing nested value for '{key}' on line {line.number}"
                    )
                item_mapping[key], index = _parse_block(
                    lines, index, lines[index].indent
                )
            if index < len(lines) and lines[index].indent > indent:
                extra_indent = lines[index].indent
                extra, index = _parse_mapping(lines, index, extra_indent)
                overlap = set(item_mapping).intersection(extra)
                if overlap:
                    duplicate = sorted(overlap)[0]
                    raise ReferenceValidationError(
                        f"Duplicate key '{duplicate}' in list mapping"
                    )
                item_mapping.update(extra)
            result.append(item_mapping)
            continue
        result.append(_parse_scalar(raw_item, line.number))
        index += 1
        if index < len(lines) and lines[index].indent > indent:
            raise ReferenceValidationError(
                f"Scalar list item cannot have nested content on line {lines[index].number}"
            )
    return result, index


def _split_mapping_entry(line: _Line) -> Tuple[str, str]:
    if ":" not in line.content:
        raise ReferenceValidationError(f"Expected a mapping on line {line.number}")
    key, value = line.content.split(":", 1)
    key = key.strip()
    if not key or key.startswith(("!", "&", "*")) or key == "<<":
        raise ReferenceValidationError(f"Unsupported YAML key on line {line.number}")
    return key, value.strip()


def _looks_like_mapping(value: str) -> bool:
    return ":" in value and not value.startswith(("'", '"', "[", "{"))


def _parse_scalar(value: str, line_number: int) -> Any:
    if len(value) > MAX_SCALAR_CHARS:
        raise ReferenceValidationError(
            f"Scalar exceeds the {MAX_SCALAR_CHARS}-character limit on line {line_number}"
        )
    if value.startswith(("!", "&", "*")) or " !!" in value:
        raise ReferenceValidationError(f"Unsupported or unsafe YAML feature on line {line_number}")
    if value.startswith('"'):
        try:
            parsed = json.loads(value)
        except (json.JSONDecodeError, RecursionError) as error:
            raise ReferenceValidationError(
                f"Invalid quoted scalar on line {line_number}: {error}"
            ) from error
        if not isinstance(parsed, str):
            raise ReferenceValidationError(f"Expected a string on line {line_number}")
        return parsed
    if value.startswith("'"):
        if not value.endswith("'") or len(value) < 2:
            raise ReferenceValidationError(f"Invalid quoted scalar on line {line_number}")
        return value[1:-1].replace("''", "'")
    if value.startswith(("[", "{")):
        try:
            return json.loads(value)
        except json.JSONDecodeError as error:
            raise ReferenceValidationError(
                f"Invalid inline collection on line {line_number}: {error}"
            ) from error
    lowered = value.lower()
    if lowered in {"true", "false"}:
        return lowered == "true"
    if lowered in {"null", "~"}:
        return None
    try:
        return int(value)
    except ValueError:
        try:
            return float(value)
        except ValueError:
            return value


def _validate_loaded_shape(value: Any, depth: int = 0) -> None:
    if depth > MAX_YAML_NESTING:
        raise ReferenceValidationError(
            f"Reference data exceeds the {MAX_YAML_NESTING}-level nesting limit"
        )
    if isinstance(value, dict):
        if len(value) > MAX_COLLECTION_ITEMS:
            raise ReferenceValidationError("Reference mapping exceeds the item limit")
        for key, child in value.items():
            if not isinstance(key, str) or len(key) > MAX_SCALAR_CHARS:
                raise ReferenceValidationError("Reference mapping key exceeds the scalar limit")
            _validate_loaded_shape(child, depth + 1)
        return
    if isinstance(value, list):
        if len(value) > MAX_COLLECTION_ITEMS:
            raise ReferenceValidationError("Reference list exceeds the item limit")
        for child in value:
            _validate_loaded_shape(child, depth + 1)
        return
    if isinstance(value, str) and len(value) > MAX_SCALAR_CHARS:
        raise ReferenceValidationError(
            f"Reference scalar exceeds the {MAX_SCALAR_CHARS}-character limit"
        )
