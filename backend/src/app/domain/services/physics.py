"""Authoritative potato physics.

Pure functions — no framework, no state. See ``docs/game-rules.md`` §7.
"""

from __future__ import annotations

import math

from ..value_objects import Position, Velocity

_EPS = 1e-9
_MAX_BOUNCES_PER_TICK = 4
_SURFACE_NUDGE = 1e-4


_Vec = tuple[float, float]


def _sub(a: _Vec, b: _Vec) -> _Vec:
    return (a[0] - b[0], a[1] - b[1])


def _add(a: _Vec, b: _Vec) -> _Vec:
    return (a[0] + b[0], a[1] + b[1])


def _mul(a: _Vec, k: float) -> _Vec:
    return (a[0] * k, a[1] * k)


def _dot(a: _Vec, b: _Vec) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _length(a: _Vec) -> float:
    return math.hypot(a[0], a[1])


def _normalize(a: _Vec) -> _Vec:
    length = _length(a)
    if length < _EPS:
        return (0.0, 0.0)
    return (a[0] / length, a[1] / length)


def reflect_velocity(velocity: Velocity, normal: Velocity) -> Velocity:
    """Elastic reflection of ``velocity`` about ``normal`` (unit vector)."""

    v: _Vec = (velocity.vx, velocity.vy)
    n: _Vec = (normal.vx, normal.vy)
    factor = 2.0 * _dot(v, n)
    reflected = _sub(v, _mul(n, factor))
    return Velocity(reflected[0], reflected[1])


def clamp_speed(velocity: Velocity, min_speed: float, max_speed: float) -> Velocity:
    """Clamp the magnitude of ``velocity`` into ``[min_speed, max_speed]``."""

    v: _Vec = (velocity.vx, velocity.vy)
    speed = _length(v)
    if speed < _EPS:
        return Velocity(0.0, 0.0)
    target = min(max(speed, min_speed), max_speed)
    scaled = _mul(v, target / speed)
    return Velocity(scaled[0], scaled[1])


def sweep_hit_time(
    p0: Position, p1: Position, center: Position, radius: float
) -> float | None:
    """
    Earliest ``t`` in ``[0, 1]`` where the segment ``p0 -> p1`` enters the circle.

    Returns ``0.0`` when ``p0`` is already inside the circle, ``None`` when the
    segment misses. This is the swept/CCD check (KC-C3).
    """

    direction: _Vec = (p1.x - p0.x, p1.y - p0.y)
    origin: _Vec = (p0.x - center.x, p0.y - center.y)

    a = _dot(direction, direction)
    if a < _EPS:
        return 0.0 if _length(origin) <= radius else None

    b = 2.0 * _dot(origin, direction)
    c = _dot(origin, origin) - radius * radius
    if c <= 0.0:
        return 0.0

    discriminant = b * b - 4.0 * a * c
    if discriminant < 0.0:
        return None

    root = math.sqrt(discriminant)
    t_near = (-b - root) / (2.0 * a)
    if 0.0 <= t_near <= 1.0:
        return t_near
    return None


def _arena_exit_time(p0: _Vec, step: _Vec, center: _Vec, radius: float) -> float | None:
    """``t`` in ``[0, 1]`` where a segment starting inside the circle exits it."""

    origin = _sub(p0, center)
    a = _dot(step, step)
    if a < _EPS:
        return None
    if _dot(origin, origin) > radius * radius:
        return None

    b = 2.0 * _dot(origin, step)
    discriminant = b * b - 4.0 * a * (_dot(origin, origin) - radius * radius)
    if discriminant < 0.0:
        return None

    root = math.sqrt(discriminant)
    t_far = (-b + root) / (2.0 * a)
    if 0.0 <= t_far <= 1.0:
        return t_far
    return None


def advance_potato(
    position: Position,
    velocity: Velocity,
    dt: float,
    *,
    cursors: list[tuple[Position, Velocity]],
    arena_center: Position,
    arena_radius: float,
    potato_radius: float,
    cursor_radius: float,
    wall_restitution: float,
    cursor_bounce_transfer: float,
    min_speed: float,
    max_speed: float,
) -> tuple[Position, Velocity]:
    """Integrate the potato for ``dt`` seconds, bouncing off cursors and walls."""

    if dt <= 0.0:
        return position, velocity

    p: _Vec = (position.x, position.y)
    v: _Vec = (velocity.vx, velocity.vy)
    remaining = dt

    center: _Vec = (arena_center.x, arena_center.y)
    allowed_radius = max(arena_radius - potato_radius, _EPS)
    combined_radius = potato_radius + cursor_radius

    for _ in range(_MAX_BOUNCES_PER_TICK):
        if remaining <= _EPS or _length(v) < _EPS:
            break

        step = _mul(v, remaining)
        end = _add(p, step)

        best_t = 1.0
        normal: _Vec | None = None
        cursor_velocity: _Vec | None = None
        cursor_center: _Vec | None = None

        for cursor_position, cursor_vel in cursors:
            t = sweep_hit_time(
                Position(p[0], p[1]),
                Position(end[0], end[1]),
                cursor_position,
                combined_radius,
            )
            if t is None or t >= best_t:
                continue
            contact = _add(p, _mul(step, t))
            best_t = t
            center_vec = (cursor_position.x, cursor_position.y)
            normal = _normalize(_sub(contact, center_vec))
            cursor_velocity = (cursor_vel.vx, cursor_vel.vy)
            cursor_center = center_vec

        wall_t = _arena_exit_time(p, step, center, allowed_radius)
        if wall_t is not None and wall_t < best_t:
            contact = _add(p, _mul(step, wall_t))
            best_t = wall_t
            normal = _normalize(_sub(contact, center))
            cursor_velocity = None
            cursor_center = None

        p = _add(p, _mul(step, best_t))

        if normal is None:
            break

        normal_speed = _dot(v, normal)
        restitution = 1.0 if cursor_velocity is not None else wall_restitution
        v = _sub(v, _mul(normal, (1.0 + restitution) * normal_speed))

        if cursor_velocity is not None:
            push = max(0.0, _dot(cursor_velocity, normal))
            v = _add(v, _mul(normal, push * cursor_bounce_transfer))

        speed = _length(v)
        if speed < _EPS:
            v = _mul(normal, min_speed)
            speed = min_speed
        target = min(max(speed, min_speed), max_speed)
        v = _mul(v, target / speed)

        if cursor_center is not None:
            p = _add(cursor_center, _mul(normal, combined_radius + _SURFACE_NUDGE))
        else:
            p = _add(center, _mul(normal, allowed_radius - _SURFACE_NUDGE))
        remaining *= 1.0 - best_t

    offset = _sub(p, center)
    distance = _length(offset)
    if distance > allowed_radius:
        p = _add(center, _mul(_normalize(offset), allowed_radius))

    return Position(p[0], p[1]), Velocity(v[0], v[1])


__all__ = ["advance_potato", "clamp_speed", "reflect_velocity", "sweep_hit_time"]
