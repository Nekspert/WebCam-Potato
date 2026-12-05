from pydantic import BaseModel, ConfigDict, Field


class LeaderboardItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    rank: int = Field()
    player_id: str = Field()
    username: str = Field()
    wins: int = Field()
    losses: int = Field()


class LeaderboardResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    items: list[LeaderboardItemResponse] = Field(default_factory=list)
    total: int = Field()
