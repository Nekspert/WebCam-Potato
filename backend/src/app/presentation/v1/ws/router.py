"""WebSocket v1 router aggregate (contract §2.1).

Mounts ``/api/v1/ws/{room_code}?token=<JWT>`` and adds only the ``/ws`` segment:
the version prefix belongs to ``v1/router.py``.
"""

from fastapi import APIRouter

from app.core.config import get_api_config

router = APIRouter(prefix=get_api_config().v1.ws_prefix)
