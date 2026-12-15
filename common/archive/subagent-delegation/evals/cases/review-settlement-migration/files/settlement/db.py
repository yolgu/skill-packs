"""Connection and transaction handling for the settlement database."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


def connect(path: Path | str) -> sqlite3.Connection:
    """Open the database in autocommit mode.

    The sqlite3 module's implicit transactions are switched off on purpose: every
    write that must be atomic goes through `transaction()`, so the boundaries are
    visible at the call site instead of depending on which statement ran first.
    """
    connection: sqlite3.Connection = sqlite3.connect(str(path), isolation_level=None)
    return connection


@contextmanager
def transaction(connection: sqlite3.Connection) -> Iterator[None]:
    """Run the enclosed statements as one unit: all of them commit, or none do."""
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        connection.execute("ROLLBACK")
        raise
    connection.execute("COMMIT")
