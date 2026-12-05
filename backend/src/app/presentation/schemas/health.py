from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str
    version: str


class ReadinessResponse(HealthResponse):
    checks: dict[str, str] = Field(default_factory=dict)
