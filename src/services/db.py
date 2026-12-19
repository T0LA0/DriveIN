"""Database location and connection helper."""
import os
import pyodbc
DRIVER = os.getenv("DB_DRIVER","ODBC DRIVER 17 for SQL Server")
SERVER = os.getenv("DB_SERVER", "localhost")
DATABASE = os.getenv("DB_NAME", "master")

def connection_string() -> str:
    return (
        f"DRIVER={{{DRIVER}}};"
        f"SERVER={SERVER};"
        f"DATABASE={DATABASE};"
        "Trusted_Connection=yes;"
        "TrustServerCertificate=yes;"
    )

def connect() -> pyodbc.Connection:
    return pyodbc.connect(connection_string(), autocommit=False)
