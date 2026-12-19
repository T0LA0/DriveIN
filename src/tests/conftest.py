"""Shared test helpers. pytest loads this file automatically."""

import copy
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

import pytest

from services.models import AdminRequest, Credential, FrozenModel, Section, Spot, User
from services.sql_storage import SqlStorage
from services.storage import TABLES, Fields, StorageInterface, TableName

UNIQUE = {TableName.USERS: [("name",)], TableName.SECTIONS: [("name",)], TableName.SPOTS: [("section_id", "label")]}


def _same(a: Any, b: Any, column: str) -> bool:
    if column == "name" and isinstance(a, str) and isinstance(b, str):
        return a.casefold() == b.casefold()  # name columns compare case-insensitively
    return a == b


def _matches(row: Fields, equals: Fields) -> bool:
    return all(_same(row.get(col), value, col) for col, value in equals.items())


class FakeStorage:
    """In-memory StorageInterface that follows the contract rules in storage.py.
    Keeps plain rows like a real database, and returns models."""

    def __init__(self) -> None:
        self.tables: dict[TableName, dict[str, Fields]] = {}

    def _rows(self, model: type[FrozenModel]) -> dict[str, Fields]:
        return self.tables.setdefault(TABLES[model], {})

    def add(self, item: FrozenModel) -> bool:
        table = TABLES[type(item)]
        rows = self._rows(type(item))
        row = item.model_dump()
        if row["id"] in rows:
            return False
        for cols in UNIQUE.get(table, []):
            if any(_matches(r, {c: row[c] for c in cols}) for r in rows.values()):
                return False
        rows[row["id"]] = row
        return True

    def get[M: FrozenModel](self, model: type[M], id: str) -> M | None:
        row = self._rows(model).get(id)
        return model.model_validate(row) if row else None

    def find[M: FrozenModel](self, model: type[M], **equals: Any) -> list[M]:
        return [model.model_validate(r) for r in self._rows(model).values() if _matches(r, equals)]

    def update(self, model: type[FrozenModel], id: str, changes: Fields, only_if: Fields | None = None) -> bool:
        row = self._rows(model).get(id)
        if row is None or not _matches(row, only_if or {}):
            return False
        row.update(changes)
        return True

    def delete(self, model: type[FrozenModel], **equals: Any) -> int:
        rows = self._rows(model)
        gone = [id for id, r in rows.items() if _matches(r, equals)]
        for id in gone:
            del rows[id]
        return len(gone)

    @contextmanager
    def transaction(self) -> Generator[None]:
        saved = copy.deepcopy(self.tables)
        try:
            yield
        except BaseException:
            self.tables = saved  # roll back
            raise


def _clear_sql(s: SqlStorage) -> None:
    # child tables first so foreign keys don't block deletion
    for model in (Spot, Section, AdminRequest, Credential, User):
        s.delete(model)


@pytest.fixture(params=[FakeStorage, SqlStorage])  # add a real storage class here and every test runs on it too
def storage(request: pytest.FixtureRequest) -> Generator[StorageInterface]:
    instance = request.param()
    if isinstance(instance, SqlStorage):
        _clear_sql(instance)
    yield instance
    if isinstance(instance, SqlStorage):
        _clear_sql(instance)
        instance.close()
