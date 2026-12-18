from contextlib import AbstractContextManager
from enum import StrEnum
from typing import Any, Protocol

from services.models import AdminRequest, Credential, FrozenModel, Section, Spot, User

Fields = dict[str, Any]


class TableName(StrEnum):
    USERS = "users"
    CREDENTIALS = "credentials"
    ADMIN_REQUESTS = "admin_requests"
    SECTIONS = "sections"
    SPOTS = "spots"


TABLES: dict[type[FrozenModel], TableName] = {
    User: TableName.USERS,
    Credential: TableName.CREDENTIALS,
    AdminRequest: TableName.ADMIN_REQUESTS,
    Section: TableName.SECTIONS,
    Spot: TableName.SPOTS,
}


class StorageInterface(Protocol):
    """Every field name passed in (`changes`, `only_if`, `**equals`) must be a field of `model`;
    an unknown name raises ValueError, so typos fail loudly instead of doing nothing."""

    def add(self, item: FrozenModel) -> bool:
        """Insert the item into its model's table. False (nothing saved) if the id or a UNIQUE value is taken."""
        ...

    def get[M: FrozenModel](self, model: type[M], id: str) -> M | None:
        """The item with this id, or None."""
        ...

    def find[M: FrozenModel](self, model: type[M], **equals: Any) -> list[M]:
        """Every item whose fields equal the given values; no values = every item. Any order."""
        ...

    def update(self, model: type[FrozenModel], id: str, changes: Fields, only_if: Fields | None = None) -> bool:
        """ATOMIC: apply changes to the item with this id, only if its fields equal `only_if`.
        False (nothing changed) if no such item, or `only_if` did not match."""
        ...

    def delete(self, model: type[FrozenModel], **equals: Any) -> int:
        """Delete every item whose fields equal the given values. The number deleted."""
        ...

    def transaction(self) -> AbstractContextManager[None]:
        """`with storage.transaction():` everything inside commits together, or not at all if it raises."""
        ...
