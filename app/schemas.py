from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AgentCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    agent_code: str = Field(
        min_length=3,
        max_length=64,
        pattern=r"^[A-Za-z0-9_-]+$"
    )

    name: str = Field(min_length=1, max_length=120)


class AgentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agent_code: str
    name: str
    status: str
    created_at: datetime
    last_seen: datetime | None


class AgentRegistrationResponse(AgentResponse):
    device_token: str


class LocationCreate(BaseModel):
    client_request_id: UUID | None = None
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy: float | None = Field(default=None, ge=0)
    speed: float | None = Field(default=None, ge=0)
    heading: float | None = Field(default=None, ge=0, le=360)
    recorded_at: datetime | None = None


class LocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agent_id: int
    latitude: float
    longitude: float
    accuracy: float | None
    speed: float | None
    heading: float | None
    recorded_at: datetime


class MessageCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    body: str = Field(min_length=1, max_length=280)


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agent_id: int
    body: str
    status: str
    created_at: datetime
    delivered_at: datetime | None
