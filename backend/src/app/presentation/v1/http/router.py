"""HTTP v1 router aggregate (contract §1).

Resource routers (``auth``, ``rooms``, ``leaderboard``, ``rtc``) mount here and
nowhere else; ``/v1`` belongs to ``v1/router.py``. A resource module missing
from this file is silently absent from the API (architecture doc §4.2).
"""

from fastapi import APIRouter

router = APIRouter()
