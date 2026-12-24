from pydantic import BaseModel, ConfigDict, Field


class IceServerResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid", populate_by_name=True, from_attributes=True
    )

    urls: list[str]
    username: str | None = Field(default=None)
    credential: str | None = Field(default=None)
    credential_type: str | None = Field(default=None, alias="credentialType")
    ttl_sec: int | None = Field(default=None)


class RtcConfigResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    ice_servers: list[IceServerResponse] = Field(default_factory=list)
