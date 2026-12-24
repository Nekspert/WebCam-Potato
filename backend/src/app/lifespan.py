import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.bootstrap import periodic
from app.core.config import get_run_config
from app.core.logging import (
    _log_background_exit,
    start_queue_listener,
    stop_queue_listener,
)
from app.core.security import SigningKeysMissingError, signing_keys_present
from app.presentation.dependencies import AppContainer

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if not signing_keys_present():
        if get_run_config().debug:
            logger.warning("JWT keys missing; auth endpoints will fail")
        else:
            raise SigningKeysMissingError("JWT keys required")

    container: AppContainer = app.state.container
    start_background: bool = app.state.start_background

    tasks: list[asyncio.Task[None]] = []
    listener_started = False

    try:
        # Inside ``try``: if anything below fails, the listener still gets
        # its stop; ``listener_started`` keeps stop from running when start
        # itself never happened.
        start_queue_listener()
        listener_started = True

        if start_background:
            schedule: tuple[tuple[str, float, Callable[[], Awaitable[None]]], ...] = (
                (
                    "match-loop",
                    1 / container.rules.tick_rate,
                    container.run_match_loop.execute,
                ),
                (
                    "heartbeat",
                    container.rules.heartbeat_interval,
                    container.handle_heartbeat.execute,
                ),
                (
                    "room-sweep",
                    container.rules.room_sweep_interval,
                    container.expire_idle_rooms.execute,
                ),
            )
            # Created one at a time and appended immediately: a failure on
            # the Nth ``create_task`` must not orphan the first N-1 tasks.
            for task_name, interval, action in schedule:
                task = asyncio.create_task(
                    periodic(interval, action, name=task_name),
                    name=task_name,
                )
                task.add_done_callback(lambda t: _log_background_exit(t, logger))
                tasks.append(task)
        yield
    finally:
        for task in tasks:
            task.cancel()

        results = await asyncio.gather(*tasks, return_exceptions=True)
        for task, result in zip(tasks, results, strict=True):
            if isinstance(result, BaseException) and not isinstance(
                result, asyncio.CancelledError
            ):
                logger.error(
                    "Background task %s ended with %r",
                    task.get_name(),
                    result,
                )

        try:
            await container.aclose()
        finally:
            # Runs even when ``aclose`` fails: the drain thread must not
            # survive a half-finished shutdown.
            if listener_started:
                stop_queue_listener()
