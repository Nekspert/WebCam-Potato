from collections.abc import Mapping

from app.application.dto.read_models import PlayerRecord
from app.application.dto.realtime import RealtimeEvent, RealtimeEventType
from app.domain.entities import Match
from app.domain.exceptions import InvalidRoomStateError
from app.domain.value_objects import PlayerId


def match_finished(
    match: Match, records: Mapping[PlayerId, PlayerRecord]
) -> RealtimeEvent:
    if match.finish_reason is None:
        raise InvalidRoomStateError(
            message="Cannot map match_finished for an unfinished match",
            details={"match_id": match.match_id.value},
        )

    return RealtimeEvent(
        type=RealtimeEventType.MATCH_FINISHED,
        data={
            "match_id": match.match_id.value,
            "reason": match.finish_reason.value,
            "winner_id": match.winner_id.value if match.winner_id else None,
            "draw": match.draw,
            "players": [
                {
                    "player_id": participant.player_id.value,
                    "username": participant.username.value,
                    "score": match.score[participant.player_id],
                    "wins": records[participant.player_id].wins,
                    "losses": records[participant.player_id].losses,
                }
                for participant in match.participants
            ],
        },
    )
