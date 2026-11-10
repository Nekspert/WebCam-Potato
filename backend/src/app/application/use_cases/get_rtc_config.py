import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import timedelta

from app.application.dto.results import RtcConfigResult, RtcIceServerResult
from app.application.ports import Clock
from app.core.config import TURNConfig


@dataclass(frozen=True, slots=True, kw_only=True)
class GetRtcConfigUseCase:
    """Issue short-lived, stateless ICE configuration (FR-14, KC-W3).

    STUN entries are always returned from configuration. When TURN is
    enabled, credentials use coturn's REST API shared-secret scheme:
    ``username = <expiry_epoch>:<random_label>`` and
    ``credential = base64(HMAC-SHA1(secret, username))``. The secret never
    leaves application and no credential is persisted.
    """

    _clock: Clock
    _turn: TURNConfig

    async def execute(self) -> RtcConfigResult:
        servers: list[RtcIceServerResult] = []
        if self._turn.stun_urls:
            servers.append(RtcIceServerResult(urls=list(self._turn.stun_urls)))
        if not self._turn.turn_enabled:
            return RtcConfigResult(ice_servers=servers)

        expires_at = self._clock.now() + timedelta(seconds=self._turn.turn_ttl)
        username = f"{int(expires_at.timestamp())}:{secrets.token_urlsafe(8)}"
        digest = hmac.new(
            self._turn.turn_static_auth_secret.encode("utf-8"),
            username.encode("utf-8"),
            hashlib.sha1,
        ).digest()
        credential = base64.b64encode(digest).decode("ascii")
        servers.append(
            RtcIceServerResult(
                urls=list(self._turn.turn_urls),
                username=username,
                credential=credential,
                credential_type=self._turn.turn_credential_type,
                ttl_sec=self._turn.turn_ttl,
            )
        )
        return RtcConfigResult(ice_servers=servers)
