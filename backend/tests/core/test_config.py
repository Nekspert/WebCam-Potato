import pytest

from app.core.config import GameRulesConfig

pytestmark = pytest.mark.unit


def test_rate_limit_and_lifecycle_defaults_match_contract() -> None:
    rules = GameRulesConfig()

    assert rules.guest_auth_per_minute == 10
    assert rules.room_lookup_per_minute == 30
    assert rules.join_room_per_minute == 10
    assert rules.malformed_frame_limit == 10
    assert rules.malformed_frame_window == 60
    assert rules.join_room_timeout == 5
    assert rules.grace_reconnect == 10
    assert rules.room_sweep_interval == 30
    assert rules.cursor_abuse_factor == 2.0
    assert rules.cursor_abuse_window == 5
