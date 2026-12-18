"""Shared test helpers. pytest loads this file automatically."""

import copy
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest

from services.storage import Row, Table

UNIQUE = {Table.USERS: [("name",)], Table.SECTIONS: [("name",)], Table.SPOTS: [("section_id", "number")]}


def _same(a: Any, b: Any, column: str) -> bool:
    if column == "name" and isinstance(a, str) and isinstance(b, str):
        return a.casefold() == b.casefold()  # name columns compare case-insensitively
    return a == b


def _matches(row: Row, equals: Row) -> bool:
    return all(_same(row.get(col), value, col) for col, value in equals.items())


class FakeStorage:
    """In-memory StorageInterface that follows the contract rules in storage.py."""

    def __init__(self) -> None:
        self.tables: dict[Table, dict[str, Row]] = {}

    def _table(self, table: Table) -> dict[str, Row]:
        return self.tables.setdefault(table, {})

    def add(self, table: Table, row: Row) -> bool:
        rows = self._table(table)
        if row["id"] in rows:
            return False
        for cols in UNIQUE.get(table, []):
            if any(_matches(r, {c: row[c] for c in cols}) for r in rows.values()):
                return False
        rows[row["id"]] = dict(row)
        return True

    def get(self, table: Table, id: str) -> Row | None:
        row = self._table(table).get(id)
        return dict(row) if row else None

    def find(self, table: Table, **equals: Any) -> list[Row]:
        return [dict(r) for r in self._table(table).values() if _matches(r, equals)]

    def update(self, table: Table, id: str, changes: Row, only_if: Row | None = None) -> bool:
        row = self._table(table).get(id)
        if row is None or not _matches(row, only_if or {}):
            return False
        row.update(changes)
        return True

    def delete(self, table: Table, **equals: Any) -> int:
        rows = self._table(table)
        gone = [id for id, r in rows.items() if _matches(r, equals)]
        for id in gone:
            del rows[id]
        return len(gone)

    @contextmanager
    def transaction(self) -> Iterator[None]:
        saved = copy.deepcopy(self.tables)
        try:
            yield
        except BaseException:
            self.tables = saved  # roll back
            raise


@pytest.fixture
def storage() -> FakeStorage:
    return FakeStorage()
