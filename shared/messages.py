"""Strict, bounded action-only client messages; clients cannot submit game state."""

from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    TypeAdapter,
    field_validator,
)

from shared.actions import Action


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NamedMessage(Message):
    name: str = Field(default="Player", min_length=1, max_length=20)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        value = value.strip()
        if not value or not all(character.isalnum() or character in " _-" for character in value):
            raise ValueError(
                "Use a short name containing letters, digits, spaces, underscores or hyphens"
            )
        return value


class CreateRoom(NamedMessage):
    type: Literal["CREATE_ROOM"]


class JoinRoom(NamedMessage):
    type: Literal["JOIN_ROOM"]
    room_id: str = Field(pattern=r"^[A-Z2-9]{6}$")


class FindMatch(NamedMessage):
    type: Literal["FIND_MATCH"]


class CancelMatch(Message):
    type: Literal["CANCEL_MATCH"]


class LeaveRoom(Message):
    type: Literal["LEAVE_ROOM"]


class Reconnect(Message):
    type: Literal["RECONNECT"]
    room_id: str = Field(pattern=r"^[A-Z2-9]{6}$")
    resume_token: str = Field(min_length=32, max_length=100)


class PlayerReady(Message):
    type: Literal["PLAYER_READY"]
    ready: StrictBool = True


class PlayerAction(Message):
    type: Literal["PLAYER_ACTION"]
    seq: StrictInt = Field(ge=1, le=2**53 - 1)
    action: Action
    move: StrictInt = Field(default=0, ge=-1, le=1)
    server_time_ms: StrictInt = Field(ge=0)


class Ping(Message):
    type: Literal["PING"]
    nonce: StrictInt = Field(ge=0, le=2**53 - 1)


CLIENT_MESSAGE = TypeAdapter(
    Annotated[
        CreateRoom
        | JoinRoom
        | Reconnect
        | PlayerReady
        | PlayerAction
        | Ping
        | FindMatch
        | CancelMatch
        | LeaveRoom,
        Field(discriminator="type"),
    ]
)


def parse_message(text: str):
    if len(text.encode("utf-8")) > 4096:
        raise ValueError("Message exceeds 4096 bytes")
    return CLIENT_MESSAGE.validate_json(text)
