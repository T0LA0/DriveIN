import os
from collections.abc import Generator

import pytest

from fake_storage import FakeStorage
from services.sql_storage import SqlStorage
from storage import StorageInterface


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
