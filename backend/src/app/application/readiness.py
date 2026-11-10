"""Readiness probing (contract §1.1).

Liveness answers "is the process up"; readiness answers "can it serve a match",
which needs PostgreSQL and Redis. Only the latter belongs on a
``depends_on: {condition: service_healthy}`` gate — a process-only check starts
the API against a dead database.

A :class:`Probe` is a port with no transport knowledge; the adapters live in
``infrastructure`` and the policy (which probe blocks readiness) stays here.
"""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class ProbeResult:
    """Outcome of one probe.

    ``detail`` must stay non-sensitive: an exception class name, never a DSN or
    a password.
    """

    name: str
    ok: bool
    detail: str | None = None


@runtime_checkable
class Probe(Protocol):
    """Port for a single dependency check."""

    name: str

    async def __call__(self) -> ProbeResult: ...


@runtime_checkable
class ReadinessSource(Protocol):
    """Port for whatever hands out the current probe set (see ``infrastructure``)."""

    def probes(self) -> Sequence[Probe]: ...


@dataclass(frozen=True, slots=True)
class ReadinessReport:
    """Folded verdict over every probe; the transport layer only maps it."""

    results: tuple[ProbeResult, ...]

    @property
    def ready(self) -> bool:
        return all(result.ok for result in self.results)

    def as_details(self) -> dict[str, str]:
        """Per-dependency detail for the response body."""
        return {result.name: result.detail or "ok" for result in self.results}


async def check_readiness(
    probes: Sequence[Probe],
    timeout_sec: float = 2.0,
) -> ReadinessReport:
    """Probe every dependency and report all of them, not just the first failure.

    Probes run concurrently (``max(probes)`` instead of their sum) and a dead
    dependency never hides the healthy ones; ``timeout_sec`` bounds the one
    failure mode a probe cannot catch itself — a socket that hangs instead of
    refusing.
    """
    names = [probe.name for probe in probes]
    gathered = await asyncio.gather(
        *(asyncio.wait_for(probe(), timeout_sec) for probe in probes),
        return_exceptions=True,
    )

    results = tuple(
        outcome
        if isinstance(outcome, ProbeResult)
        else ProbeResult(name=name, ok=False, detail=type(outcome).__name__)
        for name, outcome in zip(names, gathered, strict=True)
    )
    return ReadinessReport(results=results)
