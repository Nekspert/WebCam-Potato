from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.presentation.v1.schemas.enums import RoomStatus


class RoomPlayerResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    player_id: str = Field()
    username: str = Field()
    ready: bool = Field()


class RoomCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RoomCreatedResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    room_code: str = Field()
    host_player_id: str = Field()
    # Presentation-owned enum: a new domain RoomState fails here at lookup
    # instead of silently appearing on the wire (contract §1.4/§1.5).
    status: RoomStatus = Field()
    max_players: int = Field()
    players: list[RoomPlayerResponse] = Field(default_factory=list)
    created_at: datetime = Field()
    expires_at: datetime = Field()
    share_url: str = Field()


class RoomResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    room_code: str = Field()
    host_player_id: str = Field()
    status: RoomStatus = Field()
    max_players: int = Field()
    players: list[RoomPlayerResponse] = Field(default_factory=list)
    created_at: datetime = Field()
    expires_at: datetime = Field()
