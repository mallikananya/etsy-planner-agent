from __future__ import annotations

import hashlib
import os
import stat
import tempfile
from pathlib import Path, PurePosixPath


MAX_INPUT_BYTES = 8 * 1024 * 1024


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def confined_file_bytes(
    root: str | Path,
    relative_path: str,
    *,
    expected_sha256: str,
    max_bytes: int = MAX_INPUT_BYTES,
) -> bytes:
    base = Path(root)
    if base.is_symlink() or not base.is_dir():
        raise ValueError("Artifact root must be an existing non-symlink directory.")
    posix = PurePosixPath(relative_path)
    if posix.is_absolute() or any(part in {"", ".", ".."} for part in posix.parts):
        raise ValueError("Artifact relative_path must remain inside its root.")
    try:
        trusted_root = base.resolve(strict=True)
    except FileNotFoundError as exc:
        raise ValueError("Artifact path escapes or is missing from its root.") from exc
    directory_flags = os.O_RDONLY
    if hasattr(os, "O_DIRECTORY"):
        directory_flags |= os.O_DIRECTORY
    if hasattr(os, "O_NOFOLLOW"):
        directory_flags |= os.O_NOFOLLOW
    file_flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        file_flags |= os.O_NOFOLLOW
    descriptors = []
    try:
        current = os.open(str(trusted_root), directory_flags)
        descriptors.append(current)
        for component in posix.parts[:-1]:
            current = os.open(component, directory_flags, dir_fd=current)
            descriptors.append(current)
        descriptor = os.open(posix.parts[-1], file_flags, dir_fd=current)
        descriptors.append(descriptor)
        details = os.fstat(descriptor)
        if not stat.S_ISREG(details.st_mode):
            raise ValueError("Artifact path is not a regular file.")
        size = details.st_size
        if size > max_bytes:
            raise ValueError("Artifact exceeds the selected byte limit.")
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            content = handle.read(max_bytes + 1)
    except (FileNotFoundError, NotADirectoryError, OSError) as exc:
        raise ValueError("Artifact path escapes, uses a symlink, or is missing from its root.") from exc
    finally:
        for open_descriptor in reversed(descriptors):
            os.close(open_descriptor)
    if len(content) > max_bytes:
        raise ValueError("Artifact exceeds the selected byte limit.")
    if sha256_bytes(content) != expected_sha256:
        raise ValueError("Artifact file hash does not match the verified manifest.")
    return content


def prepare_directory(path: str | Path) -> Path:
    destination = Path(path)
    _reject_symlink_components(destination)
    destination.mkdir(parents=True, exist_ok=True)
    _reject_symlink_components(destination)
    return destination


def atomic_write(path: str | Path, content: bytes) -> Path:
    destination = Path(path)
    prepare_directory(destination.parent)
    if destination.exists() and destination.is_symlink():
        raise ValueError("Output destination cannot be a symlink.")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}-", suffix=".tmp", dir=str(destination.parent)
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        if destination.is_symlink():
            raise ValueError("Output destination cannot be a symlink.")
        os.replace(str(temporary), str(destination))
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return destination


def _reject_symlink_components(path: Path) -> None:
    current = path
    while True:
        if current.is_symlink():
            raise ValueError("Output paths cannot contain symlinks.")
        if current == current.parent:
            return
        current = current.parent
