from datetime import datetime, timezone
from enum import StrEnum
from typing import Annotated
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

HexId = Annotated[str, Field(pattern=r"^[0-9a-f]{8}$")]
Name = Annotated[str, Field(min_length=1, max_length=30)]
HashedPass = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]  


def id_gen() -> str:
    return uuid4().hex[:8]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True)


class User(FrozenModel):
    class Level(StrEnum):
        ADMIN = "admin"
        USER = "user"

    name: Name
    lvl: Level = Level.USER
    active: bool = True
    created_at: datetime = Field(default_factory=utcnow)
    last_login: datetime | None = None 
    id: HexId = Field(default_factory=id_gen)


class Credential(FrozenModel):
    """A user's password hash, kept apart from User so a User can never carry it."""

    id: HexId  
    hashed_pass: HashedPass = Field(repr=False)


class AdminRequest(FrozenModel):
    class Status(StrEnum):
        PENDING = "pending"
        APPROVED = "approved"
        DENIED = "denied"

    user_id: HexId
    status: Status = Status.PENDING
    created_at: datetime = Field(default_factory=utcnow)
    decided_by: HexId | None = None
    decided_at: datetime | None = None
    id: HexId = Field(default_factory=id_gen)


class Session(FrozenModel):
    id: HashedPass  
    user_id: HexId
    expires_at: datetime


class Section(FrozenModel):
    name: Name
    prefix: str  
    active: bool = True
    created_at: datetime = Field(default_factory=utcnow)
    id: HexId = Field(default_factory=id_gen)


class Spot(FrozenModel):
    section_id: HexId
    label: str 
    active: bool = True
    occupied_since: datetime | None = None  # None = free
    occupied_by: HexId | None = None
    id: HexId = Field(default_factory=id_gen)

    @property
    def occupied(self) -> bool:
        return self.occupied_since is not None


