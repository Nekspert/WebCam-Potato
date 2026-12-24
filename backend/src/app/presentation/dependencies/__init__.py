"""Unversioned, transport-agnostic ``Depends`` providers.

The root answers one question: *how to get a handle* — the application
container stored on ``app.state`` by ``create_app``, identically for every
version and both transports. What a request *means* in a given version
belongs to ``v1/dependencies/``; how a transport's input arrives (Bearer
header vs ``?token=``) belongs to ``v1/http/dependencies/`` and
``v1/ws/dependencies/`` (architecture doc §4.2, правило 5).
"""

from typing import Annotated

from fastapi import Depends
from starlette.requests import HTTPConnection

from app.presentation.dependencies.container import AppContainer


def get_container(request: HTTPConnection) -> AppContainer:
    return request.app.state.container


ContainerDep = Annotated[AppContainer, Depends(get_container)]
