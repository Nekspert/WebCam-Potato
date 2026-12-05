"""Process-level composition helpers owned by neither domain nor transport.

``periodic`` paces one-pass background use cases (match loop, heartbeat,
room sweep) on an absolute-deadline schedule and owns their *failure*
policy: a failed pass never retries immediately, repeated failures back
off, and the exception log is throttled. ``build_container`` is the single
production wiring point for infrastructure adapters.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from starlette.websockets import WebSocket

from app.core.config import get_logging_config
from app.presentation.dependencies import AppContainer

logger = logging.getLogger(__name__)


async def periodic(
    interval: float,
    action: Callable[[], Awaitable[None]],
    *,
    name: str = "periodic",
    failure_log_interval: float = get_logging_config()._default_failure_log_interval,
    max_backoff: float = get_logging_config()._default_max_backoff,
) -> None:
    """Run ``action`` once per ``interval`` until canceled.

    A successful pass keeps an absolute-deadline cadence: a slow pass skips
    whole missed periods instead of drifting behind (the game loop must not
    queue a burst of catch-up ticks).

    A failing pass never retries immediately — the next attempt waits at
    least one interval, doubling up to ``2**_BACKOFF_CAP`` intervals while
    failures repeat, capped at ``max_backoff`` seconds. Without this a dead
    dependency turns the loop into a tight spin (observed: ~10**6 log lines
    in 30 s). The first failure logs a traceback; further failures are
    summarized at most once per ``failure_log_interval`` seconds with the
    consecutive-failure count, so the log stays reviewable while the cause
    is ongoing. ``name`` only labels log lines; the asyncio task name is
    set where the task is created.
    """
    if interval <= 0:
        raise ValueError(f"periodic interval must be positive, got {interval!r}")

    loop = asyncio.get_running_loop()
    next_at = loop.time()
    consecutive_failures = 0
    last_failure_log: float | None = None

    while True:
        try:
            await action()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            consecutive_failures += 1
            now = loop.time()
            backoff = min(
                interval
                * (
                    2
                    ** min(consecutive_failures - 1, get_logging_config()._backoff_cap)
                ),
                max_backoff,
            )
            next_at = now + backoff
            if (
                last_failure_log is None
                or now - last_failure_log >= failure_log_interval
            ):
                logger.error(
                    "Background pass %s failed (%d consecutive): %s",
                    name,
                    consecutive_failures,
                    exc,
                    # Traceback only for the first failure: repeated stacks
                    # from the same ongoing cause are log spam, not signal.
                    exc_info=exc if last_failure_log is None else None,
                )
                last_failure_log = now
            await asyncio.sleep(backoff)
            continue

        if consecutive_failures:
            logger.info(
                "Background pass %s recovered after %d failures",
                name,
                consecutive_failures,
            )
            consecutive_failures = 0

        next_at += interval
        delay = next_at - loop.time()
        if delay < 0:
            missed = int(-delay // interval) + 1
            next_at += missed * interval
            logger.warning("Background pass %s skipped %d periods", name, missed)
            delay = next_at - loop.time()
        await asyncio.sleep(delay)


def build_container() -> AppContainer:
    """Wire production adapters; raises until they exist.

    The container is constructed exactly once per process, here — next to
    nothing else knows how the pieces fit together. Until the real
    repositories, clock, rate limiter, schedulers, connection manager and
    readiness probes exist, a *loud* failure is the correct behavior: an
    accidental production start must not silently fall back to test fakes.
    Tests inject their own container into ``create_app`` instead.
    """
    raise NotImplementedError(
        "Production adapters are not implemented; inject a test container into create_app()",
    )


def _passthrough_handle(websocket: WebSocket) -> WebSocket:
    """Fake-mode default: fakes treat the raw socket as an opaque handle.
    Production MUST inject the adapter's handle - the real
    adapters fail fast with TypeError on a raw socket otherwise."""

    return websocket
