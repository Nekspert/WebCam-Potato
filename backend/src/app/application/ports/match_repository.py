from typing import Protocol

from app.domain.entities import Match


class MatchRepository(Protocol):
    """Port: persistence of finished matches in PostgreSQL.

    ``save`` accepts only ended matches (``match.is_ended`` with a
    ``timer`` or ``forfeit`` finish reason, draws included). An
    ``aborted`` match must not be persisted: that decision belongs to
    ``FinishMatchUseCase``, not to the adapter. ``save`` is an idempotent
    upsert keyed by ``match_id``, so a retry after a failure must not
    create a duplicate row.
    """

    async def save(self, match: Match) -> None: ...
