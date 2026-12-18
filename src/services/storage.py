"""Storage contract: a generic table store every database backend implements.

The store knows tables and rows, nothing else. Rows are plain dicts; the managers turn them
into models (models.py) and back. Business rules never live here.

Rules for implementers (SQLite now, SQL Server later):
- Values going in are str, int, bool, None, or timezone-aware UTC datetime.
  Values coming out may be the same types, or ISO text for datetimes and 0/1 for bools.
- In `find`, `update(only_if=...)` and `delete`, a None value means "IS NULL".
- `name` columns compare case-insensitively (SQLite: COLLATE NOCASE; SQL Server's default collation already is).
- `transaction()` makes every call inside it one all-or-nothing unit.

Tables (column names = model field names):
- users:          id PK, name UNIQUE, lvl, active, created_at, last_login, hashed_pass
- admin_requests: id PK, user_id -> users.id, status, created_at, decided_by, decided_at
- sections:       id PK, name UNIQUE, active, created_at
- spots:          id PK, section_id -> sections.id, number, active, occupied_since; UNIQUE (section_id, number)
"""

from contextlib import AbstractContextManager
from enum import StrEnum
from typing import Any, Protocol

Row = dict[str, Any]
class TableName(StrEnum):
    USERS = "users"
    ADMIN_REQUESTS = "admin_requests"
    SECTIONS = "sections"
    SPOTS = "spots"


class StorageInterface(Protocol):
    def add(self, table: TableName, row: Row) -> bool:
        """Insert a row. False (nothing saved) if the id or a UNIQUE value is taken."""
        ...

    def get(self, table: TableName, id: str) -> Row | None:
        """The row with this id, or None."""
        ...

    def find(self, table: TableName, **equals: Any) -> list[Row]:
        """Every row whose columns equal the given values; no values = every row. Any order."""
        ...

    def update(self, table: TableName, id: str, changes: Row, only_if: Row | None = None) -> bool:
        """ATOMIC: apply changes to the row with this id, only if its columns equal `only_if`.
        False (nothing changed) if no such row, or `only_if` did not match."""
        ...

    def delete(self, table: TableName, **equals: Any) -> int:
        """Delete every row whose columns equal the given values. The number deleted."""
        ...

    def transaction(self) -> AbstractContextManager[None]:
        """`with storage.transaction():` everything inside commits together, or not at all if it raises."""
        ...
