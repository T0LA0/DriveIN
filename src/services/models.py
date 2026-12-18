"""Data models shared by services, views and storage backends. Pure data: no database code here."""

from datetime import datetime, timezone
from enum import StrEnum
from typing import Annotated
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

HexId = Annotated[str, Field(pattern=r"^[0-9a-f]{8}$")]
Name = Annotated[str, Field(min_length=1, max_length=30)]


def id_gen() -> str:
    return uuid4().hex[:8]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Frozen(BaseModel):
    """Read-only snapshot of a database row. Change data through the service, then read again."""

    model_config = ConfigDict(frozen=True)


class User(Frozen):
    class Level(StrEnum):
        ADMIN = "admin"
        USER = "user"

    name: Name
    lvl: Level = Level.USER
    active: bool = True
    created_at: datetime = Field(default_factory=utcnow)
    last_login: datetime | None = None  # None = never logged in
    id: HexId = Field(default_factory=id_gen)


class AdminRequest(Frozen):
    class Status(StrEnum):
        PENDING = "pending"
        APPROVED = "approved"
        DENIED = "denied"

    user_id: HexId
    status: Status = Status.PENDING
    created_at: datetime = Field(default_factory=utcnow)
    decided_by: HexId | None = None  # admin who approved/denied; None while pending
    decided_at: datetime | None = None
    id: HexId = Field(default_factory=id_gen)


class Section(Frozen):
    name: Name
    active: bool = True
    created_at: datetime = Field(default_factory=utcnow)
    id: HexId = Field(default_factory=id_gen)


class Spot(Frozen):
    section_id: HexId
    number: int = Field(ge=1)  # order inside its section; label is "<section name>-<number>"
    active: bool = True
    occupied_since: datetime | None = None  # None = free
    id: HexId = Field(default_factory=id_gen)

    @property
    def occupied(self) -> bool:
        return self.occupied_since is not None
