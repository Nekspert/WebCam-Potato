import base64
import datetime as dt
import hashlib
import hmac

import pytest

from app.application.use_cases import GetRtcConfigUseCase
from app.core.config import TURNConfig
from tests.application.fakes import FakeClock

pytestmark = pytest.mark.unit

NOW = dt.datetime(2026, 1, 1, 12, 0, 0, tzinfo=dt.UTC)


@pytest.mark.asyncio
async def test_turn_disabled_returns_only_configured_stun_servers(
    clock: FakeClock,
) -> None:
    turn = TURNConfig(
        turn_enabled=False,
        stun_urls=["stun:one.example:3478", "stun:two.example:3478"],
    )
    use_case = GetRtcConfigUseCase(_clock=clock, _turn=turn)

    result = await use_case.execute()

    assert len(result.ice_servers) == 1
    server = result.ice_servers[0]
    assert server.urls == ["stun:one.example:3478", "stun:two.example:3478"]
    assert server.username is None
    assert server.credential is None
    assert server.credential_type is None
    assert server.ttl_sec is None


@pytest.mark.asyncio
async def test_no_stun_urls_does_not_emit_an_invalid_empty_ice_server(
    clock: FakeClock,
) -> None:
    use_case = GetRtcConfigUseCase(
        _clock=clock,
        _turn=TURNConfig(turn_enabled=False, stun_urls=[]),
    )

    result = await use_case.execute()

    assert result.ice_servers == []


@pytest.mark.asyncio
async def test_turn_enabled_issues_expiring_hmac_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = FakeClock(NOW)
    monkeypatch.setattr(
        "app.application.use_cases.get_rtc_config.secrets.token_urlsafe",
        lambda _length: "fixed-label",
    )
    turn = TURNConfig(
        turn_enabled=True,
        turn_static_auth_secret="shared-secret",
        turn_urls=["turn:turn.example:3478", "turns:turn.example:5349"],
        stun_urls=["stun:stun.example:3478"],
        turn_ttl=600,
        turn_credential_type="password",
    )

    result = await GetRtcConfigUseCase(_clock=clock, _turn=turn).execute()

    assert len(result.ice_servers) == 2
    assert result.ice_servers[0].urls == ["stun:stun.example:3478"]
    relay = result.ice_servers[1]
    assert relay.urls == ["turn:turn.example:3478", "turns:turn.example:5349"]
    assert relay.username == "1767269400:fixed-label"
    assert relay.credential_type == "password"
    assert relay.ttl_sec == 600

    expected = base64.b64encode(
        hmac.new(
            b"shared-secret",
            relay.username.encode("utf-8"),
            hashlib.sha1,
        ).digest()
    ).decode("ascii")
    assert relay.credential == expected


@pytest.mark.asyncio
async def test_each_turn_credential_uses_a_fresh_random_label(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = FakeClock(NOW)
    labels = iter(["first", "second"])
    monkeypatch.setattr(
        "app.application.use_cases.get_rtc_config.secrets.token_urlsafe",
        lambda _length: next(labels),
    )
    turn = TURNConfig(
        turn_enabled=True,
        turn_static_auth_secret="secret",
        turn_urls=["turn:example"],
    )
    use_case = GetRtcConfigUseCase(_clock=clock, _turn=turn)

    first = await use_case.execute()
    second = await use_case.execute()

    assert first.ice_servers[1].username != second.ice_servers[1].username
    assert first.ice_servers[1].credential != second.ice_servers[1].credential


def test_turn_config_rejects_enabled_turn_without_secret_or_urls() -> None:
    with pytest.raises(ValueError, match="TURN_STATIC_AUTH_SECRET"):
        TURNConfig(turn_enabled=True, turn_urls=["turn:example"])

    with pytest.raises(ValueError, match="TURN_URLS"):
        TURNConfig(turn_enabled=True, turn_static_auth_secret="secret")
