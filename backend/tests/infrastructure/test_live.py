import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from app.application.dto.commands import SetReadyCommand
from app.application.exceptions import ActiveRoomConflictError, RoomCodeConflictError
from app.application.use_cases import SetReadyUseCase, StartMatchUseCase
from app.core.config import GameRulesConfig
from app.domain.entities import Player, Room
from app.domain.enums import AvatarMode, RoomState
from app.domain.exceptions import InvalidRoomStateError
from app.domain.value_objects import RoomCode, Username
from app.infrastructure import live
from tests.application.fakes import FakeClock, FakeRealtimeGateway, FakeStartScheduler

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]
NOW = datetime(2026, 1, 1, tzinfo=UTC)
TTL = timedelta(minutes=6)


def lobby(code: str, host: Player | None = None) -> Room:
    return Room.create(
        host or Player(username=Username("alice")),
        code=RoomCode(code),
        created_at=NOW,
        ttl=TTL,
        avatar_mode=AvatarMode.WEBCAM,
    )


def add_opponent(room: Room) -> None:
    room.add_player(Player(username=Username("bob")), avatar_mode=AvatarMode.AVATAR)
    for player in room.players:
        room.mark_ready(player.id, True)


async def test_room_conflicts_leave_previous_memberships_intact() -> None:
    rooms = live.MemoryRoomRepository(now=lambda: NOW)
    alice = Player(username=Username("alice"))
    first = lobby("ABCD", alice)
    await rooms.create(first)
    with pytest.raises(RoomCodeConflictError):
        await rooms.create(lobby("ABCD"))
    with pytest.raises(ActiveRoomConflictError):
        await rooms.create(lobby("WXYZ", alice))
    assert await rooms.find_by_code(RoomCode("WXYZ")) is None

    second = lobby("WXYZ", Player(username=Username("bob")))
    await rooms.create(second)
    edit = await rooms.find_by_code_for_update(second.code)
    edit.add_player(alice, avatar_mode=AvatarMode.WEBCAM)
    with pytest.raises(ActiveRoomConflictError):
        await rooms.save(edit)
    assert (await rooms.find_active_by_player(alice.id)).code == first.code
    assert len((await rooms.find_by_code(second.code)).players) == 1


async def test_isolated_writes_cannot_overwrite_a_newer_or_recreated_room() -> None:
    rooms = live.MemoryRoomRepository(now=lambda: NOW)
    room = lobby("ABCD")
    record = await rooms.create(room)
    record.players.clear()
    room.members.clear()
    winner = await rooms.find_by_code_for_update(room.code)
    loser = await rooms.find_by_code_for_update(room.code)
    winner.mark_ready(room.host_player_id, True)
    await rooms.save(winner)
    assert (await rooms.find_by_code(room.code)).players[0].ready
    with pytest.raises(InvalidRoomStateError):
        await rooms.save(loser)
    await rooms.delete(room.code)
    await rooms.create(lobby("ABCD"))
    with pytest.raises(InvalidRoomStateError):
        await rooms.save(winner)


async def test_expired_lobby_releases_membership_before_the_sweep() -> None:
    clock = FakeClock(NOW)
    rooms = live.MemoryRoomRepository(now=clock.now)
    old = lobby("ABCD")
    alice = old.players[0]
    await rooms.create(old)
    clock.set(old.expires_at)
    assert await rooms.find_active_by_player(alice.id) is None
    assert [r.code for r in await rooms.find_expired(clock.now())] == [old.code]
    new = Room.create(
        alice,
        avatar_mode=AvatarMode.WEBCAM,
        code=RoomCode("WXYZ"),
        created_at=clock.now(),
        ttl=TTL,
    )
    await rooms.create(new)
    await rooms.delete(old.code)
    await rooms.delete(old.code)
    assert (await rooms.find_active_by_player(alice.id)).code == new.code


async def test_running_room_is_active_past_ttl_and_finish_releases_all_members() -> (
    None
):
    clock = FakeClock(NOW)
    rooms = live.MemoryRoomRepository(now=clock.now)
    room = lobby("ABCD")
    add_opponent(room)
    await rooms.create(room)
    await rooms.mark_finished(room.code)
    edit = await rooms.find_by_code_for_update(room.code)
    edit.start_match(now=NOW)
    await rooms.save(edit)
    clock.set(room.expires_at)
    for player in room.players:
        assert (
            await rooms.find_active_by_player(player.id)
        ).status is RoomState.RUNNING
    assert await rooms.find_expired(clock.now()) == []
    await rooms.mark_finished(room.code)
    await rooms.mark_finished(room.code)
    assert (await rooms.find_by_code(room.code)).status is RoomState.FINISHED
    assert await rooms.find_expired(clock.now()) == []
    for player in room.players:
        assert await rooms.find_active_by_player(player.id) is None


async def test_match_store_preserves_live_identity_and_only_one_finalizer_claims_it() -> (
    None
):
    matches = live.MemoryMatchStore()
    room = lobby("ABCD")
    rival = lobby("ABCD")
    add_opponent(room)
    add_opponent(rival)
    match, duplicate = room.start_match(now=NOW), rival.start_match(now=NOW)
    assert matches.put(match)
    assert not matches.put(duplicate)
    assert matches.get(room.code) is match
    snapshot = matches.list()
    assert matches.remove(room.code) is match
    assert matches.remove(room.code) is None
    assert matches.list() == []
    assert snapshot[0] is match


async def test_scheduler_replaces_and_cancels_pending_actions_by_room() -> None:
    scheduler = live.DeadlineScheduler()
    first, second = RoomCode("ABCD"), RoomCode("WXYZ")
    fired = asyncio.Event()
    calls = []

    async def record(name: str) -> None:
        calls.append(name)
        fired.set()

    scheduler.schedule(first, delay_seconds=0, action=lambda: record("replaced"))
    scheduler.schedule(second, delay_seconds=0, action=lambda: record("cancelled"))
    scheduler.cancel(second)
    scheduler.cancel(second)
    scheduler.schedule(first, delay_seconds=0, action=lambda: record("current"))
    await asyncio.wait_for(fired.wait(), 1)
    await scheduler.aclose()
    assert calls == ["current"]


async def test_shutdown_drains_a_fired_action_and_discards_pending_deadlines() -> None:
    scheduler = live.DeadlineScheduler()
    code = RoomCode("ABCD")
    entered, finish = asyncio.Event(), asyncio.Event()
    completed = []

    async def active() -> None:
        entered.set()
        await finish.wait()
        completed.append("active")

    async def pending() -> None:
        completed.append("pending")

    scheduler.schedule(code, delay_seconds=0, action=active)
    await asyncio.wait_for(entered.wait(), 1)
    scheduler.cancel(code)
    scheduler.schedule(code, delay_seconds=3600, action=pending)
    closing = asyncio.create_task(scheduler.aclose())
    await asyncio.sleep(0)
    assert not closing.done()
    finish.set()
    await asyncio.wait_for(closing, 1)
    await scheduler.aclose()
    assert completed == ["active"]


async def test_cancel_before_action_enters_prevents_stale_work() -> None:
    scheduler = live.DeadlineScheduler()
    code = RoomCode("ABCD")
    cancelled = asyncio.Event()
    ran = False

    async def action() -> None:
        nonlocal ran
        ran = True

    def cancel() -> None:
        scheduler.cancel(code)
        cancelled.set()

    scheduler.schedule(code, delay_seconds=0, action=action)
    asyncio.get_running_loop().call_later(0, cancel)
    await asyncio.wait_for(cancelled.wait(), 1)
    await scheduler.aclose()
    assert not ran


async def test_slow_ready_broadcast_cannot_reschedule_after_unready() -> None:
    entered, finish = asyncio.Event(), asyncio.Event()

    class PausedDelivery(FakeRealtimeGateway):
        async def broadcast(self, room_code, event):
            if not entered.is_set():
                entered.set()
                await finish.wait()
            await super().broadcast(room_code, event)

    clock = FakeClock(NOW)
    rooms = live.MemoryRoomRepository(now=clock.now)
    room = lobby("ABCD")
    add_opponent(room)
    room.mark_ready(room.host_player_id, False)
    await rooms.create(room)
    scheduler = FakeStartScheduler()
    gateway = PausedDelivery()
    rules = GameRulesConfig()
    start = StartMatchUseCase(
        _rooms=rooms,
        _match_store=live.MemoryMatchStore(),
        _clock=clock,
        _realtime_gateway=gateway,
        _rules=rules,
    )
    ready = SetReadyUseCase(
        _rooms=rooms,
        _clock=clock,
        _realtime_gateway=gateway,
        _rules=rules,
        _scheduler=scheduler,
        _start_match=start,
    )
    command = {"room_code": room.code.value, "player_id": room.host_player_id.value}
    first = asyncio.create_task(ready.execute(SetReadyCommand(**command, ready=True)))
    await asyncio.wait_for(entered.wait(), 1)
    await ready.execute(SetReadyCommand(**command, ready=False))
    finish.set()
    await first
    assert scheduler.pending == {}
