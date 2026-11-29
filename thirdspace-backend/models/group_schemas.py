from pydantic import BaseModel, ConfigDict, Field


class GroupCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=40)


class GroupInvite(BaseModel):
    userId: str = Field(min_length=1, max_length=128)


class GroupMessage(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    msgId: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9-]+$")
    text: str = Field(min_length=1, max_length=2000)


class GroupAck(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=200)