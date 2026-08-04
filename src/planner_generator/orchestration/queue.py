"""Closed JSON queue/config loading and atomic job-history persistence."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from typing import Any, Mapping

from planner_generator.campaign.io import atomic_write
from planner_generator.opportunities.models import OpportunityQueue

from .models import ProductJob


MAX_CONFIG_BYTES = 4 * 1024 * 1024


def load_json_object(path: str | Path, *, maximum_bytes: int = MAX_CONFIG_BYTES) -> Mapping[str, Any]:
    if isinstance(maximum_bytes, bool) or not isinstance(maximum_bytes, int) or maximum_bytes < 1:
        raise ValueError("maximum_bytes must be a positive integer.")
    content = _descriptor_file_bytes(path, maximum_bytes=maximum_bytes)
    try:
        payload = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Configuration must be valid UTF-8 JSON.") from error
    if not isinstance(payload, dict):
        raise ValueError("Configuration root must be an object.")
    return payload


def _descriptor_file_bytes(path: str | Path, *, maximum_bytes: int) -> bytes:
    """Read an exact regular file while rejecting symlinks in every path component."""
    absolute = Path(os.path.abspath(os.fspath(path)))
    components = absolute.parts
    directory_flags = os.O_RDONLY
    if hasattr(os, "O_DIRECTORY"):
        directory_flags |= os.O_DIRECTORY
    if hasattr(os, "O_NOFOLLOW"):
        directory_flags |= os.O_NOFOLLOW
    file_flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        file_flags |= os.O_NOFOLLOW
    descriptors = []
    content = b""
    try:
        current = os.open(absolute.anchor, directory_flags)
        descriptors.append(current)
        for component in components[1:-1]:
            current = os.open(component, directory_flags, dir_fd=current)
            descriptors.append(current)
        descriptor = os.open(components[-1], file_flags, dir_fd=current)
        descriptors.append(descriptor)
        details = os.fstat(descriptor)
        if not stat.S_ISREG(details.st_mode):
            raise ValueError("Configuration path must be a regular file.")
        if details.st_size > maximum_bytes:
            raise ValueError("Configuration exceeds the {} byte limit.".format(maximum_bytes))
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            content = handle.read(maximum_bytes + 1)
    except ValueError:
        raise
    except (FileNotFoundError, NotADirectoryError, OSError) as error:
        raise ValueError("Configuration path is missing or contains a symlink.") from error
    finally:
        for descriptor in reversed(descriptors):
            os.close(descriptor)
    if len(content) > maximum_bytes:
        raise ValueError("Configuration exceeds the {} byte limit.".format(maximum_bytes))
    return content


def load_opportunity_queue(path: str | Path) -> OpportunityQueue:
    return OpportunityQueue.from_dict(load_json_object(path))


def write_job_history(path: str | Path, job: ProductJob) -> Path:
    return write_json(path, job.to_dict())


def load_job_history(path: str | Path) -> ProductJob:
    return ProductJob.from_dict(load_json_object(path))


def write_json(path: str | Path, payload: Any) -> Path:
    content = (json.dumps(payload, sort_keys=True, indent=2) + "\n").encode("utf-8")
    return atomic_write(Path(path), content)
