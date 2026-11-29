from datetime import datetime
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field


class PostCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=500)


class ProfileCreate(BaseModel):
    answers: list[Annotated[int, Field(ge=1, le=5)]] = Field(min_length=10, max_length=10)
    interests: list[str] = Field(min_length=3, max_length=20)


class InterestsUpdate(BaseModel):
    interests: list[str] = Field(min_length=3, max_length=20)


class UsernameSet(BaseModel):
    username: str = Field(min_length=1, max_length=40)  # fully validated in the route


class BioUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    bio: str = Field(default="", max_length=160)


class LocationUpdate(BaseModel):
    lat: float = Field(ge=-90, le=90, examples=[40.7128])
    lng: float = Field(ge=-180, le=180, examples=[-74.0060])


class SendMessage(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    msgId: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9-]+$")
    recipientId: str = Field(min_length=1, max_length=128)
    text: str = Field(min_length=1, max_length=2000)


class AckMessages(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=100)


class ReportCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    targetType: Literal["user", "post", "plan", "group"]
    targetId: str = Field(min_length=1, max_length=128)
    reason: Literal[
        "spam", "harassment", "hate", "sexual", "violence", "impersonation", "underage", "other"
    ]
    details: str = Field(default="", max_length=500)


class SettingsUpdate(BaseModel):
    locationPaused: bool | None = None
    messagePolicy: Literal["everyone", "following", "nobody"] | None = None
    showActivity: bool | None = None


class PlanCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    text: str = Field(min_length=3, max_length=200)
    startsAt: datetime | None = None
    duration: Literal["1d", "3d", "7d"] = "3d"
    spots: int | None = Field(default=None, ge=1, le=19)