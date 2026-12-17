"""NFR-01 load probe: one 60 Hz match-loop pass over 10 live rooms (20 players).

Runs the production ``RunMatchLoopUseCase`` and real domain ``Match.tick`` on the
in-memory match store. The realtime gateway serializes every frame with the same
``json.dumps`` options Starlette ``send_json`` uses, but discards the bytes instead
of touching sockets — the probe measures server tick + snapshot serialization CPU.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app.application.dto.realtime import RealtimeEvent
from app.application.use_cases import RunMatchLoopUseCase
from app.application.use_cases.finish_match import FinishMatchUseCase
from app.core.config import GameRulesConfig
from app.domain.entities import Match, Player, Room
from app.domain.enums import AvatarMode
from app.domain.value_objects import RoomCode, Username
from app.infrastructure.live import MemoryMatchStore

ROOMS = 10
PASSES = 4800  # 80 simulated seconds at 60 Hz (matches last 90 s by default)


class Clock:
    def __init__(self, start: dt.datetime) -> None:
        self.now_value = start

    def now(self) -> dt.datetime:
        return self.now_value


class Gateway:
    def __init__(self) -> None:
        self.frames = 0
        self.bytes = 0

    async def broadcast(self, room_code: RoomCode, event: RealtimeEvent) -> None:
        payload = json.dumps(
            {"type": event.type.value, "data": event.data},
            separators=(",", ":"),
            ensure_ascii=False,
        )
        self.frames += 2  # 2 players per room receive the same serialized frame
        self.bytes += len(payload.encode("utf-8")) * 2


class Unused:
    async def save(self, *_args: object, **_kwargs: object) -> None: ...
    async def find_by_id(self, *_args: object, **_kwargs: object) -> None:
        return None

    async def mark_finished(self, *_args: object, **_kwargs: object) -> None: ...


def build_matches(rules: GameRulesConfig, start: dt.datetime) -> MemoryMatchStore:
    store = MemoryMatchStore()
    for index in range(ROOMS):
        room = Room.create(
            Player(username=Username(f"host{index}")),
            avatar_mode=AvatarMode.WEBCAM,
            ttl=dt.timedelta(minutes=6),
        )
        room.add_player(
            Player(username=Username(f"guest{index}")),
            avatar_mode=AvatarMode.WEBCAM,
        )
        match = Match.create_from_room(room, now=start)
        match.start(rules, now=start)
        for cursor in match.cursors:
            # Put cursors off-centre so wall/cursor collisions are exercised.
            cursor.position = type(cursor.position)(x=0.3, y=0.35)
        assert store.put(match)
    return store


async def main() -> None:
    rules = GameRulesConfig(match_duration=90, tick_rate=60)
    start = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
    clock = Clock(start)
    store = build_matches(rules, start)
    gateway = Gateway()
    unused = Unused()
    finish = FinishMatchUseCase(
        _players=unused,  # type: ignore[arg-type]
        _matches=unused,  # type: ignore[arg-type]
        _match_store=store,
        _rooms=unused,  # type: ignore[arg-type]
        _clock=clock,  # type: ignore[arg-type]
        _realtime_gateway=gateway,  # type: ignore[arg-type]
    )
    loop = RunMatchLoopUseCase(
        _match_store=store,
        _clock=clock,  # type: ignore[arg-type]
        _realtime_gateway=gateway,  # type: ignore[arg-type]
        _finish_match=finish,
    )

    step = dt.timedelta(seconds=1 / rules.tick_rate)
    samples_ms: list[float] = []
    started = time.perf_counter()
    for _ in range(PASSES):
        clock.now_value += step
        t0 = time.perf_counter()
        await loop.execute()
        samples_ms.append((time.perf_counter() - t0) * 1000)
    wall = time.perf_counter() - started

    samples_ms.sort()

    def pct(p: float) -> float:
        return samples_ms[min(len(samples_ms) - 1, round((len(samples_ms) - 1) * p))]

    active = len(store.list())
    print(f"rooms={ROOMS} players={ROOMS * 2} passes={PASSES} active_at_end={active}")
    print(
        f"mean={statistics.mean(samples_ms):.3f} ms  "
        f"p50={pct(0.50):.3f} ms  p95={pct(0.95):.3f} ms  "
        f"p99={pct(0.99):.3f} ms  max={samples_ms[-1]:.3f} ms"
    )
    print(
        f"wall={wall:.3f} s for {PASSES / rules.tick_rate:.0f} simulated s "
        f"(speedup={PASSES / rules.tick_rate / wall:.1f}x, "
        f"frames={gateway.frames}, payload_bytes={gateway.bytes})"
    )
    print(f"p95<=33ms: {pct(0.95) <= 33.0}")


if __name__ == "__main__":
    asyncio.run(main())
