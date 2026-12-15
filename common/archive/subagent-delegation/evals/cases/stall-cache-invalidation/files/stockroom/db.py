"""SQLite connections and schema.

The service opens two connections to the same database file: a writer that runs
every transaction, and a reader that serves catalog reads. WAL mode lets the reader
keep answering from the last committed state while a write transaction is open.
"""

import logging
import sqlite3
from pathlib import Path

_log: logging.Logger = logging.getLogger("stockroom.sql")

SCHEMA: str = """
CREATE TABLE IF NOT EXISTS products (
    sku TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    price_cents INTEGER NOT NULL CHECK (price_cents > 0),
    on_hand INTEGER NOT NULL CHECK (on_hand >= 0),
    reorder_level INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS products_by_category ON products (category);
CREATE TABLE IF NOT EXISTS stock_movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT NOT NULL REFERENCES products (sku),
    delta INTEGER NOT NULL,
    reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS price_changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT NOT NULL REFERENCES products (sku),
    old_price_cents INTEGER NOT NULL,
    new_price_cents INTEGER NOT NULL,
    source TEXT NOT NULL
);
"""


class StatementTrace:
    """Counts and logs the SQL one connection runs."""

    def __init__(self, label: str) -> None:
        self.label: str = label
        self.statements: int = 0
        self.selects: int = 0

    def __call__(self, statement: str) -> None:
        self.statements += 1
        compact: str = " ".join(statement.split())
        if compact.upper().startswith("SELECT"):
            self.selects += 1
        _log.debug("[%s] %s", self.label, compact)


def open_connection(database_path: Path, trace: StatementTrace) -> sqlite3.Connection:
    """Open a connection in autocommit mode; transactions are started explicitly."""
    connection: sqlite3.Connection = sqlite3.connect(database_path, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA foreign_keys=ON")
    connection.set_trace_callback(trace)
    return connection


def create_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(SCHEMA)
