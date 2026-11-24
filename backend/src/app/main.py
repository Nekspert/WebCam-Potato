"""App factory and process lifespan — the composition root.

``create_app`` builds the transport surface (routers, handlers, CORS,
state). ``lifespan`` owns everything process-scoped around it:

* the queue log listener — started inside ``try`` and tracked, so shutdown
  always stops exactly what actually started;
* the background passes (match loop, heartbeat, room sweep) — created one
  at a time so a failure part-way cannot leak the already-created tasks,
  named for logs, and given a done-callback so a pass that dies outside
  ``periodic``'s own handling is reported immediately;
* the container lifecycle — closed in reverse registration order, with the
  log listener still guaranteed its stop even if closing fails.

Application and domain are never imported from here beyond what the
container type needs: this module wires, it does not decide.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from app.bootstrap import build_container, periodic
from app.core.config import (
    get_api_config,
    get_cors_config,
    get_project_config,
    get_run_config,
)
from app.core.logging import (
    _log_background_exit,
    start_queue_listener,
    stop_queue_listener,
)
from app.core.security import SigningKeysMissingError, signing_keys_present
from app.presentation.dependencies import AppContainer
from app.presentation.errors import register_exception_handlers
from app.presentation.health import build_health_router
from app.presentation.tags import OPENAPI_TAGS
from app.presentation.v1.router import build_v1_router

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


def create_app(
    container: AppContainer | None = None, *, start_background: bool = True
) -> FastAPI:
    """Build the app around an explicit container.

    Tests inject a fake container and ``start_background=False`` so the
    app boots without the 60 Hz loop; production calls ``build_container``
    and keeps the background passes on. The container is stored on
    ``app.state`` — the only bridge between this factory and the
    ``ContainerDep`` provider used by routes.
    """
    if container is None:
        container = build_container()

    project_config = get_project_config()
    api_config = get_api_config()
    cors_config = get_cors_config()

    app = FastAPI(
        lifespan=lifespan,
        version=project_config.project_version,
        title=project_config.project_title,
        description=project_config.project_description,
        openapi_tags=OPENAPI_TAGS,
    )
    app.state.container = container
    app.state.start_background = start_background

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_config.cors_allow_origins,
        allow_credentials=cors_config.cors_allow_credentials,
        allow_methods=cors_config.cors_allow_methods,
        allow_headers=cors_config.cors_allow_headers,
    )

    register_exception_handlers(app)

    app.include_router(build_health_router(container.readiness))
    app.include_router(build_v1_router(), prefix=api_config.prefix)

    return app
