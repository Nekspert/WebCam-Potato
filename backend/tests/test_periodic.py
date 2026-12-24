"""Failure-cadence contract of ``bootstrap.periodic``.

The previous implementation retried a failing action in a tight loop
(~10**6 log lines per 30 s observed). These tests pin the two properties
that must never regress: a failure waits at least one interval before the
next attempt, and the wait grows while failures repeat.
"""

import asyncio
import time
from itertools import pairwise

import pytest

from app.bootstrap import periodic

pytestmark = pytest.mark.unit


@pytest.mark.asyncio
async def test_rejects_non_positive_interval() -> None:
    async def noop() -> None: ...

    with pytest.raises(ValueError, match="positive"):
        await periodic(0, noop)

    with pytest.raises(ValueError, match="positive"):
        await periodic(-1.0, noop)


@pytest.mark.asyncio
async def test_failure_is_not_retried_immediately() -> None:
    calls: list[float] = []

    async def failing() -> None:
        # perf_counter: high resolution on Windows; loop.time() can quantize
        # two attempts into one tick and hide a real 10 ms wait.
        calls.append(time.perf_counter())
        raise RuntimeError("dependency down")

    task = asyncio.create_task(periodic(0.05, failing, name="test"))
    try:
        await asyncio.sleep(0.5)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert len(calls) >= 2  # it did run and fail
    assert len(calls) < 20  # but not in a tight loop
    gaps = [later - earlier for earlier, later in pairwise(calls)]
    assert all(gap >= 0.04 for gap in gaps)  # every retry waited >= interval


@pytest.mark.asyncio
async def test_gaps_grow_while_failures_repeat() -> None:
    calls: list[float] = []

    async def failing() -> None:
        calls.append(time.perf_counter())
        raise RuntimeError("still down")

    task = asyncio.create_task(periodic(0.05, failing, name="test"))
    try:
        await asyncio.sleep(0.45)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    gaps = [later - earlier for earlier, later in pairwise(calls)]
    assert gaps, "expected several attempts"
    assert gaps[-1] >= gaps[0]  # backoff grows while the cause persists
    assert all(gap >= 0.04 for gap in gaps)


@pytest.mark.asyncio
async def test_success_after_failure_resumes_cadence() -> None:
    """Deterministic: the loop cancels itself on the 3rd call, so the test
    never races a wall-clock window. One failure, then two paced passes."""
    calls: list[float] = []
    task: asyncio.Task[None] | None = None

    async def flaky() -> None:
        calls.append(time.perf_counter())

        if len(calls) == 1:
            raise RuntimeError("one-off")
        if len(calls) >= 3 and task is not None:
            task.cancel()  # enough evidence collected: stop cleanly

    task = asyncio.create_task(periodic(0.05, flaky, name="test"))
    with pytest.raises(asyncio.CancelledError):
        await task

    assert len(calls) == 3
    gaps = [later - earlier for earlier, later in pairwise(calls)]
    # every transition waited roughly one interval: no tight retry, and the
    # recovered loop kept its cadence (0.04 leaves room for timer resolution)
    assert all(gap >= 0.04 for gap in gaps)
