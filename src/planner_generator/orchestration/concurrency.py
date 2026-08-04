"""Bounded deterministic job-level concurrency."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import BoundedSemaphore
from typing import Callable, Iterator, Mapping, Sequence, Tuple, TypeVar


InputT = TypeVar("InputT")
OutputT = TypeVar("OutputT")


def run_concurrently(
    items: Sequence[InputT],
    worker: Callable[[InputT], OutputT],
    *,
    maximum_workers: int,
) -> Tuple[OutputT, ...]:
    if isinstance(maximum_workers, bool) or not isinstance(maximum_workers, int) or maximum_workers < 1:
        raise ValueError("maximum_workers must be a positive integer.")
    if not items:
        return ()
    with ThreadPoolExecutor(max_workers=min(maximum_workers, len(items))) as executor:
        futures = tuple(executor.submit(worker, item) for item in items)
        return tuple(future.result() for future in futures)


class ResourceLimiter:
    """Named in-process concurrency gates for bounded external subsystems."""

    def __init__(self, limits: Mapping[str, int]) -> None:
        self._semaphores = {
            name: BoundedSemaphore(value)
            for name, value in sorted(limits.items())
        }

    @contextmanager
    def acquire(self, resource: str | None) -> Iterator[None]:
        semaphore = self._semaphores.get(resource or "")
        if semaphore is None:
            yield
            return
        semaphore.acquire()
        try:
            yield
        finally:
            semaphore.release()
