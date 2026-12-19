"""Database location and connection helper (Supabase PostgreSQL)."""

import os

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

from services.storage import StorageUnavailable

load_dotenv()


def connect() -> psycopg.Connection[dict[str, object]]:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise StorageUnavailable("DATABASE_URL is not set.")
    try:
        return psycopg.connect(url, autocommit=False, connect_timeout=5, row_factory=dict_row)
    except psycopg.OperationalError as e:
        raise StorageUnavailable(str(e)) from e
