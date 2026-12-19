"""PostgreSQL (Supabase) implementation of StorageInterface."""

from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

import psycopg

from services.db import connect
from services.models import FrozenModel
from services.storage import TABLES, Fields, StorageInterface, StorageUnavailable


def _where(model: type[FrozenModel], equals: Fields) -> tuple[list[str], list[Any]]:
    StorageInterface.check_fields(model, equals.keys())
    clauses: list[str] = []
    params: list[Any] = []
    for col, val in equals.items():
        if val is None:
            clauses.append(f"{col} IS NULL")
        else:
            clauses.append(f"{col} = %s")
            params.append(val)
    return clauses, params
# _where:
# Validates every filter key against model.model_fields (raising ValueError on typos and
# blocking SQL injection), then builds SQL condition strings and `%s` parameters.
# None becomes `col IS NULL` (no parameter) because `col = NULL` never matches in SQL.


class SqlStorage(StorageInterface):
    def __init__(self, conn: psycopg.Connection[dict[str, Any]] | None = None) -> None:
        self._conn = conn or connect()
        self._in_tx = False
    # __init__:
    # Opens a PostgreSQL connection via db.connect() (configured with dict_row and a 5s
    # timeout) or uses one passed in. Tracks _in_tx so writes know whether to commit
    # immediately or defer to an enclosing `with storage.transaction():` block.

    def _commit(self) -> None:
        if not self._in_tx:
            self._conn.commit()
    # _commit:
    # Commits immediately for standalone writes, or waits when inside transaction().

    def _exec(self, sql: str, params: list[Any] | tuple[Any, ...] = ()) -> psycopg.Cursor[dict[str, Any]]:
        try:
            if self._conn.closed:
                self._conn = connect()
            return self._conn.execute(sql, params)
        except psycopg.OperationalError as e:
            raise StorageUnavailable(str(e)) from e
    # _exec:
    # Runs a parameterized query and translates connection/timeout failures into
    # StorageUnavailable as required by StorageInterface.

    def add(self, item: FrozenModel) -> bool:
        table = TABLES[type(item)]
        data = item.model_dump()
        cols = ", ".join(data.keys())
        placeholders = ", ".join("%s" for _ in data)
        sql = f"INSERT INTO {table} ({cols}) VALUES ({placeholders})"
        try:
            # savepoint ensures a duplicate error inside transaction() won't abort the outer tx
            with self._conn.transaction():
                self._exec(sql, list(data.values()))
            self._commit()
            return True
        except psycopg.errors.UniqueViolation:
            return False
    # add:
    # Inserts any FrozenModel into its table using `%s` placeholders. Wraps the INSERT
    # in a psycopg savepoint so a UniqueViolation (duplicate id or UNIQUE column) rolls
    # back only the failed INSERT and returns False without poisoning an active transaction.

    def get[M: FrozenModel](self, model: type[M], id: str) -> M | None:
        table = TABLES[model]
        row = self._exec(f"SELECT * FROM {table} WHERE id = %s", (id,)).fetchone()
        return model.model_validate(row) if row else None
    # get:
    # Fetches one row by primary key `id`. Because the connection uses dict_row and
    # Postgres TIMESTAMPTZ returns UTC-aware datetimes natively, row validates directly.

    def find[M: FrozenModel](self, model: type[M], **equals: Any) -> list[M]:
        table = TABLES[model]
        clauses, params = _where(model, equals)
        sql = f"SELECT * FROM {table}"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        rows = self._exec(sql, params).fetchall()
        return [model.model_validate(row) for row in rows]
    # find:
    # Returns every row matching all `equals` filters (or all rows if none are given).

    def update(self, model: type[FrozenModel], id: str, changes: Fields, only_if: Fields | None = None) -> bool:
        self.check_fields(model, changes.keys())
        cond_clauses, cond_params = _where(model, only_if or {})
        if not changes:
            return False
        table = TABLES[model]
        set_sql = ", ".join(f"{col} = %s" for col in changes)
        where_sql = " AND ".join(["id = %s", *cond_clauses])
        sql = f"UPDATE {table} SET {set_sql} WHERE {where_sql}"
        cursor = self._exec(sql, [*changes.values(), id, *cond_params])
        self._commit()
        return cursor.rowcount > 0
    # update:
    # Atomically updates the row with `id` in one SQL UPDATE statement, applying `changes`
    # only when `id` and every `only_if` condition match. Returns True if a row updated.

    def delete(self, model: type[FrozenModel], **equals: Any) -> int:
        table = TABLES[model]
        clauses, params = _where(model, equals)
        sql = f"DELETE FROM {table}"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        cursor = self._exec(sql, params)
        self._commit()
        return cursor.rowcount
    # delete:
    # Deletes every row matching `equals` (or all rows if none are given) and returns count.

    @contextmanager
    def transaction(self) -> Generator[None]:
        was_in_tx = self._in_tx
        self._in_tx = True
        try:
            with self._conn.transaction():
                yield
            if not was_in_tx:
                self._conn.commit()
        except psycopg.OperationalError as e:
            raise StorageUnavailable(str(e)) from e
        finally:
            self._in_tx = was_in_tx
    # transaction:
    # Groups all writes inside `with storage.transaction():` into one atomic Postgres
    # transaction (using savepoints automatically if nested). Commits on clean exit and
    # rolls back every change if any exception is raised.

    def close(self) -> None:
        self._conn.close()
    # close:
    # Closes the underlying PostgreSQL connection.
