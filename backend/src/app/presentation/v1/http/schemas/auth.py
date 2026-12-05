from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class GuestLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Shape only: the 2–20/Unicode rule lives in ``Username`` (domain), so an
    # invalid nickname reaches the client as ``USERNAME_INVALID`` (§1.2) — a
    # schema length limit would turn it into ``VALIDATION_ERROR``.
    username: str


class GuestPlayerResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    player_id: str = Field()
    username: str = Field()
    token: str = Field()
    created_at: datetime = Field()
    is_new: bool = Field()


class PlayerProfileResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    player_id: str = Field()
    username: str = Field()
    wins: int = Field()
    losses: int = Field()
    matches_played: int = Field()
    created_at: datetime = Field()
    current_room_code: str | None = Field(default=None)
