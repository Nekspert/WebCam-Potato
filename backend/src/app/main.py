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

from collections.abc import Callable

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware
from starlette.websockets import WebSocket

from app.core.config import (
    get_api_config,
    get_cors_config,
    get_project_config,
)
from app.infrastructure.realtime import WsHandle
from app.presentation.dependencies import AppContainer
from app.presentation.errors import register_exception_handlers
from app.presentation.health import build_health_router
from app.presentation.tags import OPENAPI_TAGS
from app.presentation.v1.router import build_v1_router

from .bootstrap import _passthrough_handle, build_container
from .lifespan import lifespan


def create_app(
    container: AppContainer | None = None,
    *,
    start_background: bool = True,
    make_handle: Callable[[WebSocket], object] | None = None,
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
        make_handle = make_handle or WsHandle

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
    app.include_router(
        build_v1_router(make_handle=make_handle or _passthrough_handle),
        prefix=api_config.prefix,
    )

    return app
