import copy
import os
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

import pytest

from models import AdminRequest, Credential, FrozenModel, Section, Session, Spot, User
from services.sql_storage import SqlStorage
from storage import TABLES, Fields, StorageInterface, TableName

UNIQUE = {TableName.USERS: [("name",)], TableName.SECTIONS: [("name",)], TableName.SPOTS: [("section_id", "label")]}


def _same(a: Any, b: Any, column: str) -> bool:
    if column == "name" and isinstance(a, str) and isinstance(b, str):
        return a.casefold() == b.casefold()
    return a == b


def _matches(row: Fields, equals: Fields) -> bool:
    return all(_same(row.get(col), value, col) for col, value in equals.items())


class FakeStorage(StorageInterface):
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
        self.check_fields(model, equals)
        return [model.model_validate(r) for r in self._rows(model).values() if _matches(r, equals)]

    def update(self, model: type[FrozenModel], id: str, changes: Fields, only_if: Fields | None = None) -> bool:
        self.check_fields(model, [*changes, *(only_if or {})])
        row = self._rows(model).get(id)
        if row is None or not _matches(row, only_if or {}):
            return False
        row.update(changes)
        return True

    def delete(self, model: type[FrozenModel], **equals: Any) -> int:
        self.check_fields(model, equals)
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
            self.tables.clear()  # roll back in place: the app shares this dict between pages
            self.tables.update(saved)
            raise


def _clear_sql(s: SqlStorage) -> None:
    s._exec("TRUNCATE TABLE spots, sections, sessions, admin_requests, credentials, users")
    s._commit()


@pytest.fixture(scope="session")
def _sql_storage() -> Generator[SqlStorage]:
    """These tests empty the database, so they only ever use TEST_DATABASE_URL, never the real one."""
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    if url == os.getenv("DATABASE_URL"):
        pytest.fail("TEST_DATABASE_URL is the real database, and the tests would empty it")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", url)  # a reconnect must not reach the real database either
        s = SqlStorage()
        yield s
        _clear_sql(s)
        s.close()


@pytest.fixture(params=["fake", "sql"])  # every test runs on both FakeStorage and real Supabase SqlStorage
def storage(request: pytest.FixtureRequest) -> Generator[StorageInterface]:
    if request.param == "fake":
        yield FakeStorage()
        return
    s: SqlStorage = request.getfixturevalue("_sql_storage")
    _clear_sql(s)
    yield s
    _clear_sql(s)
