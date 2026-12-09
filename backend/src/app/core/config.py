import logging
import os
from functools import lru_cache
from pathlib import Path
from typing import Final, Literal, cast, get_args
from urllib.parse import quote

from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LOG_DEFAULT_FORMAT = (
    "[%(asctime)s] #%(levelname)-8s %(filename)s:%(lineno)d - %(name)s - %(message)s"
)

BASE_DIR = Path(__file__).resolve().parents[3]
CERTS_DIR = BASE_DIR / "certs"

AppEnv = Literal["local", "prod"]
APP_ENVS: Final[frozenset[str]] = frozenset(get_args(AppEnv))


def _resolve_app_env() -> AppEnv:
    """
    Read the development mode from the process environment only.

    ``APP_ENV`` picks the dotenv layer (.env + .env.local / .env.prod), so it
    must be known before any file is opened.
    """

    raw = os.environ.get("APP_ENV", "").strip().lower()
    if not raw:
        return "local"
    if raw not in APP_ENVS:
        raise ValueError(f"APP_ENV must be one of {sorted(APP_ENVS)}; got {raw!r}")
    return cast("AppEnv", raw)


APP_ENV: Final[AppEnv] = _resolve_app_env()


def _settings_config(env_prefix: str | None = None) -> SettingsConfigDict:
    """Dotenv layers, lowest priority first: ``.env`` then ``.env.{APP_ENV}``."""

    return SettingsConfigDict(
        env_file=(BASE_DIR / ".env", BASE_DIR / f".env.{APP_ENV}"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        env_prefix=env_prefix or "",
    )


class Settings(BaseSettings):
    model_config = _settings_config()


class AppEnvConfig(BaseModel):
    name: AppEnv = APP_ENV

    @property
    def is_prod(self) -> bool:
        return self.name == "prod"

    @property
    def is_local(self) -> bool:
        return self.name == "local"


class LoggingConfig(Settings):
    log_level: Literal["debug", "info", "warning", "error", "critical"] = "info"
    log_format: str = LOG_DEFAULT_FORMAT
    _backoff_cap: int = 5
    _default_failure_log_interval: float = 60.0
    _default_max_backoff: float = 30.0

    @property
    def log_level_value(self) -> int:
        return logging.getLevelNamesMapping()[self.log_level.upper()]


class PostgresqlConfig(Settings):
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "postgres"
    postgres_password: str = "postgres"
    postgres_db: str = "webcam_potato"

    def _build_url(self, driver: str) -> str:
        user = quote(self.postgres_user, safe="")
        password = quote(self.postgres_password, safe="")
        db_name = quote(self.postgres_db, safe="")

        return (
            f"postgresql+{driver}://{user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{db_name}"
        )

    @property
    def database_url_asyncpg(self) -> str:
        return self._build_url("asyncpg")


class DatabaseConfig(BaseModel):
    postgres: PostgresqlConfig = Field(default_factory=PostgresqlConfig)


class RedisConfig(Settings):
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_user: str | None = "default"
    redis_password: str | None = None
    redis_db: int = 0

    def _build_url(self) -> str:
        host = self.redis_host
        port = self.redis_port
        db = self.redis_db

        if not self.redis_password:
            return f"redis://{host}:{port}/{db}"

        password = quote(self.redis_password, safe="")

        if self.redis_user:
            user = quote(self.redis_user, safe="")
            return f"redis://{user}:{password}@{host}:{port}/{db}"

        return f"redis://:{password}@{host}:{port}/{db}"

    @property
    def backend_url(self) -> str:
        return self._build_url()


class BackendConfig(BaseModel):
    redis: RedisConfig = Field(default_factory=RedisConfig)


class CORSConfig(Settings):
    cors_allow_origins: list[str] = ["http://localhost:5173"]
    cors_allow_credentials: bool = True
    cors_allow_methods: list[str] = ["*"]
    cors_allow_headers: list[str] = ["*"]

    @model_validator(mode="after")
    def _reject_wildcard_with_credentials(self) -> "CORSConfig":
        if self.cors_allow_credentials and "*" in self.cors_allow_origins:
            raise ValueError(
                "CORS_ALLOW_ORIGINS=* cannot be combined with "
                "CORS_ALLOW_CREDENTIALS=true; list exact origins instead",
            )
        return self


class SecurityConfig(Settings):
    """
    RS256 (vs HS256):
    - HS256: SYMMETRIC. One secret (SECRET_KEY) is used for SIGNING AND VERIFICATION.
    The same key sings and verifies. If this key leaks, anyone can sign tokens.

    - RS256: ASYMMETRIC. There is a KEY PAIR: private + public.
    SIGNING: performed ONLY with the private key (jwt_private.pem). It is never
    shared with the frontend/clients.
    VERIFICATION: performed ONLY with the public key (jwt_public.pem). It can be
    shared safely (with frontend/microservices).

    ADVANTAGE OF RS256: separation of privileges (signing authority - backend only).
    Convenient for microservices (verification with the public key).
    JWS vs JWE: we SIGN (JWS) - the payload is readable (base64url), and integrity
    and authenticity are guaranteed. We don't encrypt.
    """

    jwt_algorithm: Literal["RS256", "RS512"] = "RS256"
    jwt_keys_dir: Path = CERTS_DIR
    jwt_private_key_filename: str = "jwt_private.pem"
    jwt_public_key_filename: str = "jwt_public.pem"
    jwt_ttl_seconds: int = Field(default=900, ge=60, le=86400)
    jwt_issuer: str = "webcam-potato-backend"  # distinguish tokens from different environments/services
    jwt_audience: str = (
        "webcam-potato-client"  # issued for one client must not be accepted by another
    )
    jwt_leeway_seconds: int = Field(
        default=5, ge=0, le=10
    )  # permissible time offset when validating exp/iat

    @field_validator("jwt_keys_dir", mode="after")
    @classmethod
    def _resolve_relative_to_backend(cls, value: Path) -> Path:
        return value if value.is_absolute() else (BASE_DIR / value).resolve()

    @property
    def jwt_private_key_path(self) -> Path:
        return self.jwt_keys_dir / self.jwt_private_key_filename

    @property
    def jwt_public_key_path(self) -> Path:
        return self.jwt_keys_dir / self.jwt_public_key_filename

    @property
    def keys_present(self) -> bool:
        return (
            self.jwt_private_key_path.is_file() and self.jwt_public_key_path.is_file()
        )


class TURNConfig(Settings):
    """
    WebRTC ICE (STUN/TURN). Enable NAT traversal:
    - STUN (Session Traversal Utilities for NAT): the client learns its OWN
    external IP:port (the NAT mapping). It helps with cone NAT, but often
    doesn't help with symmetric NAT (a relay needed).
    - TURN (Traversal Using Relays around NAT): relays media traffic THROUGH
    a TURN server. It always works, but adds load/traffic to the server.
    - ICE (Interactive Connectivity Establishment): gathers candidates
    (host, srflx=STUN, relay=TURN), tries connection pairs, and selects
    the optimal path (usually P2P, with fallback to a relay).

    TURN_STATIC_AUTH_SECRET: Shared secret between the backend and Coturn.
    The backend issues SHORT-LIVED TURN credentials (username + credential),
    and Coturn verifies their HMAC using this secret.
    """

    turn_enabled: bool = False  # enable TURN relay for NAT traversal
    turn_static_auth_secret: str = ""  # shared HMAC secret with coturn
    turn_urls: list[str] = []  # TURN server URLs (turn:// or turns://)
    stun_urls: list[str] = ["stun:stun.l.google.com:19302"]  # STUN server URLs
    turn_ttl: int = Field(
        default=600, ge=60, le=3600
    )  # TURN credential lifetime (seconds)
    turn_credential_type: Literal["password"] = "password"  # TURN credential type

    @model_validator(mode="after")
    def _require_secret_when_enabled(self) -> "TURNConfig":
        if not self.turn_enabled:
            return self
        if not self.turn_static_auth_secret:
            raise ValueError(
                "TURN_STATIC_AUTH_SECRET is required when TURN_ENABLED=true"
            )
        if not self.turn_urls:
            raise ValueError("TURN_URLS is required when TURN_ENABLED=true")
        return self


class ProjectConfig(Settings):
    project_title: str = "WebCam Potato"
    project_description: str = "Real-time multiplayer webcam potato game"
    project_version: str = "0.1.0"


class GameRulesConfig(Settings):
    """
    Tunable gameplay rules (see ``docs/game-rules.md``).

    Defaults match ``docs/api-contract.md`` §4. Every knob can be overridden
    through ``GAME_*`` environment variables (or the dotenv layers) so the feel
    of the game — speeds, bounce, respawn delay, timers — changes without code
    edits.
    """

    model_config = _settings_config("GAME_")

    autostart: int = Field(default=3, ge=0)
    max_players: int = Field(default=3, ge=2, le=3)
    match_duration: int = Field(default=90, ge=1)
    room_existing_timeout: int = Field(default=360, ge=0)
    rooms_per_minute: int = Field(default=5, ge=1)
    guest_auth_per_minute: int = Field(default=10, ge=1)
    room_lookup_per_minute: int = Field(default=30, ge=1)
    join_room_per_minute: int = Field(default=10, ge=1)
    malformed_frame_limit: int = Field(default=10, ge=1)
    malformed_frame_window: int = Field(default=60, ge=1)
    join_room_timeout: int = Field(default=5, ge=0)
    grace_reconnect: int = Field(default=10, ge=0)
    room_sweep_interval: int = Field(default=30, ge=1)

    tick_rate: int = Field(default=60, ge=1)
    respawn_delay_ms: int = Field(default=800, ge=0)
    heartbeat_interval: int = Field(default=5, ge=1)
    heartbeat_timeout: int = Field(default=15, ge=0)

    arena_radius: float = Field(default=0.5, gt=0)
    potato_radius: float = Field(default=0.035, gt=0)
    cursor_radius: float = Field(default=0.055, gt=0)
    basket_radius: float = Field(default=0.12, gt=0)

    potato_base_speed: float = Field(default=0.5, gt=0)
    potato_max_speed: float = Field(default=1.5, gt=0)
    cursor_bounce_transfer: float = Field(default=0.6, ge=0)
    wall_restitution: float = Field(default=1.0, ge=0)

    cursor_max_speed: float = Field(default=3.0, gt=0)
    cursor_rate_limit: int = Field(default=120, ge=1)
    cursor_abuse_factor: float = Field(default=2.0, gt=0)
    cursor_abuse_window: int = Field(default=5, ge=1)

    rng_seed: int | None = None


class FrontendConfig(Settings):
    frontend_url: str = "http://localhost:5173"

    @property
    def share_url_template(self) -> str:
        return f"{self.frontend_url.rstrip('/')}/join/{{room_code}}"


class ApiV1Config(BaseModel):
    prefix: str = "/v1"
    ws_prefix: str = "/ws"


class ApiConfig(BaseModel):
    prefix: str = "/api"
    v1: ApiV1Config = Field(default_factory=ApiV1Config)


class RunConfig(Settings):
    run_host: str = "0.0.0.0"
    run_port: int = 8000
    debug: bool = True


class Config(BaseModel):
    mode: AppEnvConfig = Field(default_factory=AppEnvConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    db: DatabaseConfig = Field(default_factory=DatabaseConfig)
    backend: BackendConfig = Field(default_factory=BackendConfig)
    cors: CORSConfig = Field(default_factory=CORSConfig)
    api: ApiConfig = Field(default_factory=ApiConfig)
    project: ProjectConfig = Field(default_factory=ProjectConfig)
    frontend: FrontendConfig = Field(default_factory=FrontendConfig)
    run: RunConfig = Field(default_factory=RunConfig)
    security: SecurityConfig = Field(default_factory=SecurityConfig)
    turn: TURNConfig = Field(default_factory=TURNConfig)
    game_rules: GameRulesConfig = Field(default_factory=GameRulesConfig)

    @model_validator(mode="after")
    def _enforce_prod_invariants(self) -> "Config":
        """
        Refuse to start when APP_ENV=prod is misconfigured.

        Guards DEBUG, loopback CORS origins, a non-https FRONTEND_URL, a missing
        RS256 key pair and disabled TURN — each of which otherwise stays
        invisible until a real user hits it (KC-A6, §1.9.2). All problems are
        reported at once so a deploy is fixed in one pass.
        """

        if not self.mode.is_prod:
            return self

        problems: list[str] = []

        if self.run.debug:
            problems.append("DEBUG must be false")

        loopback = [
            origin
            for origin in self.cors.cors_allow_origins
            if "localhost" in origin or "127.0.0.1" in origin
        ]
        if loopback:
            problems.append(
                "CORS_ALLOW_ORIGINS must list the deployed SPA origin, not "
                f"loopback: {', '.join(loopback)}",
            )

        if not self.frontend.frontend_url.startswith("https://"):
            problems.append("FRONTEND_URL must be an https:// URL")

        if not self.security.keys_present:
            problems.append(
                "RS256 key pair missing in "
                f"{self.security.jwt_keys_dir} — mount it read-only or generate it",
            )

        if not self.turn.turn_enabled:
            problems.append(
                "TURN_ENABLED must be true (peers cannot connect behind NAT)"
            )

        if problems:
            raise ValueError(
                "APP_ENV=prod, but the configuration is invalid:\n- "
                + "\n- ".join(problems)
            )

        return self


@lru_cache
def get_config() -> Config:
    return Config()


@lru_cache
def get_app_env_config() -> AppEnvConfig:
    return AppEnvConfig()


@lru_cache
def get_logging_config() -> LoggingConfig:
    return LoggingConfig()


@lru_cache
def get_database_config() -> DatabaseConfig:
    return DatabaseConfig()


@lru_cache
def get_backend_config() -> BackendConfig:
    return BackendConfig()


@lru_cache
def get_cors_config() -> CORSConfig:
    return CORSConfig()


@lru_cache
def get_security_config() -> SecurityConfig:
    return SecurityConfig()


@lru_cache
def get_turn_config() -> TURNConfig:
    return TURNConfig()


@lru_cache
def get_game_rules_config() -> GameRulesConfig:
    return GameRulesConfig()


@lru_cache
def get_project_config() -> ProjectConfig:
    return ProjectConfig()


@lru_cache
def get_frontend_config() -> FrontendConfig:
    return FrontendConfig()


@lru_cache
def get_api_config() -> ApiConfig:
    return ApiConfig()


@lru_cache
def get_run_config() -> RunConfig:
    return RunConfig()
