"""Closing a socket displaced by a newer one (KC-D3).

The application decides *which* connection won the ``(room, player)`` slot;
the endpoint only performs the transport close. A close at ``1000`` carries
no error frame: the old tab did nothing wrong, it was simply replaced.
"""

from app.application.dto.realtime import CloseReason
from app.domain.value_objects import PlayerId, RoomCode
from app.presentation.dependencies import AppContainer

from .schemas.outcome import HandlerOutcome


async def close_superseded(
    container: AppContainer,
    code: RoomCode,
    player_id: PlayerId,
    outcome: HandlerOutcome,
) -> None:
    """Close the handle the use case displaced, if any.

    Re-adding the *same* connection is not a supersede: the registry returns
    ``None`` for it (see ``ConnectionRegistry.add``), so this helper cannot
    close the socket that is currently serving the player.
    """

    if outcome.superseded is not None:
        await container.gateway.close(
            code, player_id, reason=CloseReason.NORMAL, connection=outcome.superseded
        )
