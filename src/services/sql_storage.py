"""SQL Server implementation of StorageInterface."""
import struct
from datetime import datetime, timedelta, timezone
from typing import Any
import pyodbc
from collections.abc import Generator, Iterable
from contextlib import contextmanager


from services.db import connect
from services.models import FrozenModel
from services.storage import TABLES, Fields, StorageInterface

SQL_SS_TIMESTAMPOFFSET = -155
DUPLICATE_ERRORS = ("(2627)","(2601)")
# converts sql format to a time format python can understand
def _decode_dto(raw: bytes) -> datetime:
    year, month, day, hour, minute, second, frac, tz_h, tz_m = struct.unpack("<6hI2h",raw)
    tz = timezone(timedelta(hours=tz_h, minutes=tz_m))
    return datetime(year, month, day, hour, minute, second, frac // 1000, tzinfo=tz)
# _decode_dto:
# SQL Server stores DATETIMEOFFSET columns in a binary C struct (ODBC type -155),
# which pyodbc does not decode into a Python datetime automatically.
# This function unpacks those raw bytes into date/time fields + nanoseconds (frac) +
# timezone offset (tz_h, tz_m), converts nanoseconds to microseconds (frac // 1000),
# and returns a timezone-aware Python datetime so Pydantic and UTC tests work.
def _validate_fields(model: type[FrozenModel], names: Iterable[str]) -> None:
    unknown = set(names) - set(model.model_fields)
    if unknown:
        raise ValueError(f"Unknown field(s) for {model.__name__}: {sorted(unknown)}")
# _validate_fields:
# Checks that every column name passed into find/update/delete is a real field on `model`.
# Because SQL column names cannot use `?` placeholders, validating them against
# model.model_fields catches typos with ValueError and blocks SQL injection.


def _where(model: type[FrozenModel], equals: Fields) -> tuple[list[str], list[Any]]:
    _validate_fields(model, equals.keys())
    clauses: list[str] = []
    params: list[Any] = []
    for col, val in equals.items():
        if val is None:
            clauses.append(f"{col} IS NULL")
        else:
            clauses.append(f"{col} = ?")
            params.append(val)
    return clauses, params
# _where:
# Converts {column: value} filters into SQL condition strings and `?` parameters.
# None becomes `col IS NULL` (no parameter) because `col = NULL` never matches in SQL.
# Returning a list of clauses lets find(), delete(), and update() all reuse this helper.

class SqlStorage(StorageInterface):
    def __init__(self,conn: pyodbc.Connection | None = None) -> None:
        self._conn = conn or connect()
        self._conn.add_output_converter(SQL_SS_TIMESTAMPOFFSET,_decode_dto)
        self._in_tx = False
        # __init__:
        # Opens a SQL Server connection via db.connect() (or uses one passed in, which is
        # handy for tests). Registers _decode_dto on that connection so every DATETIMEOFFSET
        # column read from SQL Server automatically comes back as a timezone-aware datetime.
        # Sets _in_tx = False to track whether we are currently inside `with storage.transaction():`.

    def _commit(self) -> None:
        if not self._in_tx:
            self._conn.commit()
    # saves changes in the databes when not in a transaction block

    def _to_model[M: FrozenModel](self, model: type[M], cursor: pyodbc.Cursor, row: pyodbc.Row) -> M:
        cols = [col[0] for col in cursor.description]
        return model.model_validate(dict(zip(cols,row)))
    # _to_model:
    # Converts a single raw pyodbc row (a tuple of values) into a typed Pydantic model
    # (User, Spot, Section, etc.). cursor.description holds metadata for each selected
    # column, where col[0] is the column name. Zipping column names with row values
    # produces a dict that model.model_validate() validates and turns into the model.

    def add(self, item: FrozenModel) -> bool:
        table = TABLES[type(item)]
        data = item.model_dump()
        cols = ", ".join(data.keys())
        placeholders = ", ".join("?" for _ in data)
        sql = f"INSERT INTO dbo.{table} ({cols}) VALUES ({placeholders})"
        try:
            self._conn.execute(sql, list(data.values()))
            self._commit()
            return True
        except pyodbc.IntegrityError as e:
            if any(code in str(e) for code in DUPLICATE_ERRORS):
                return False
            raise

    def get[M: FrozenModel](self, model: type[M], id: str) -> M | None:
        table = TABLES[model]
        cursor = self._conn.execute(f"SELECT * FROM dbo.{table} WHERE id = ?", (id,))
        row = cursor.fetchone()
        return self._to_model(model, cursor, row) if row else None
    # get:
    # Fetches a single row by its primary key `id` from the model's table using a
    # parameterized `WHERE id = ?` query. Calls fetchone() to get at most one row:
    # returns None if no row exists with that id, or converts the row into an instance
    # of `model` via _to_model() if found.

    def find[M: FrozenModel](self, model: type[M], **equals: Any) -> list[M]:
        table = TABLES[model]
        clauses, params = _where(model, equals)
        sql = f"SELECT * FROM dbo.{table}"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        cursor = self._conn.execute(sql, params)
        return [self._to_model(model, cursor, row) for row in cursor.fetchall()]
    # find:
    # Returns every row in the model's table that matches all `equals` filters, or every
    # row in the table when no filters are given. Uses _where() for field validation and
    # IS NULL handling, fetches all matching rows, and converts each one into an instance
    # of `model` via _to_model().

    def update(self, model: type[FrozenModel], id: str, changes: Fields, only_if: Fields | None = None) -> bool:
        _validate_fields(model, changes.keys())
        cond_clauses, cond_params = _where(model, only_if or {})
        if not changes:
            return False
        table = TABLES[model]
        set_sql = ", ".join(f"{col} = ?" for col in changes)
        where_sql = " AND ".join(["id = ?", *cond_clauses])
        sql = f"UPDATE dbo.{table} SET {set_sql} WHERE {where_sql}"
        cursor = self._conn.execute(sql, [*changes.values(), id, *cond_params])
        self._commit()
        return cursor.rowcount > 0
    # update:
    # Atomically updates the row with `id` in a single SQL UPDATE statement. Validates both
    # `changes` and `only_if` field names, puts `changes` into the SET clause, and combines
    # `id = ?` with any `only_if` conditions in the WHERE clause. Because SQL Server checks
    # WHERE and applies SET in one atomic step, two concurrent callers can't both claim the
    # same free spot or pending request. Returns True only if a row actually matched and updated.

    def delete(self, model: type[FrozenModel], **equals: Any) -> int:
        table = TABLES[model]
        clauses, params = _where(model, equals)
        sql = f"DELETE FROM dbo.{table}"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        cursor = self._conn.execute(sql, params)
        self._commit()
        return cursor.rowcount
    # delete:
    # Deletes every row in the model's table matching `equals` (or all rows if no filters
    # are given). Uses _where() for validation and IS NULL handling, commits if not inside
    # a transaction, and returns cursor.rowcount (how many rows were deleted).

    @contextmanager
    def transaction(self) -> Generator[None]:
        if self._in_tx:
            yield
            return
        self._in_tx = True
        try:
            yield
            self._conn.commit()
        except BaseException:
            self._conn.rollback()
            raise
        finally:
            self._in_tx = False
    # transaction:
    # Context manager for `with storage.transaction():`. Sets _in_tx = True so individual
    # add/update/delete calls inside the block skip committing. When the block finishes
    # without error, everything commits together in one shot. If any exception is raised,
    # rollback() undoes every change made inside the block and re-raises the error. If
    # called while already inside a transaction, it yields and lets the outer block decide.

    def close(self) -> None:
        self._conn.close()
    # close:
    # Closes the underlying pyodbc connection when the caller (or test fixture) is done.
