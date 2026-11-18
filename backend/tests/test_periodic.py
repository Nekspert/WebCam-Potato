"""Failure-cadence contract of ``bootstrap.periodic``.

The previous implementation retried a failing action in a tight loop
(~10**6 log lines per 30 s observed). These tests pin the two properties
that must never regress: a failure waits at least one interval before the
next attempt, and the wait grows while failures repeat.
"""

import asyncio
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
    loop = asyncio.get_running_loop()
    calls: list[float] = []

    async def failing() -> None:
        calls.append(loop.time())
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
    loop = asyncio.get_running_loop()
    calls: list[float] = []

    async def failing() -> None:
        calls.append(loop.time())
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
    loop = asyncio.get_running_loop()
    calls: list[float] = []
    fail_first = True

    async def flaky() -> None:
        calls.append(loop.time())
        nonlocal fail_first
        if fail_first:
            fail_first = False
            raise RuntimeError("one-off")

    task = asyncio.create_task(periodic(0.05, flaky, name="test"))
    try:
        await asyncio.sleep(0.3)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert len(calls) >= 4  # one failure + steady cadence afterwards
    gaps = [later - earlier for earlier, later in pairwise(calls[1:])]
    assert all(gap >= 0.04 for gap in gaps)  # post-recovery passes keep pace
