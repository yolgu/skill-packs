"""Write transactions on the writer connection."""

import logging
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager

_log: logging.Logger = logging.getLogger("stockroom.tx")

type AfterCommit = Callable[[], None]


class Transaction:
    """One open write transaction.

    Work that must only happen once the data is durable (notifications, for example)
    is registered with after_commit and runs right after COMMIT. A rollback drops it.
    """

    def __init__(self, number: int, connection: sqlite3.Connection) -> None:
        self.number: int = number
        self.connection: sqlite3.Connection = connection
        self._after_commit: list[AfterCommit] = []

    def after_commit(self, callback: AfterCommit) -> None:
        self._after_commit.append(callback)

    def run_after_commit(self) -> None:
        callbacks: list[AfterCommit] = self._after_commit
        self._after_commit = []
        for callback in callbacks:
            callback()

    def discard_after_commit(self) -> int:
        dropped: int = len(self._after_commit)
        self._after_commit = []
        return dropped


class TransactionManager:
    """Opens one transaction at a time on the writer connection."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection: sqlite3.Connection = connection
        self._open: Transaction | None = None
        self._last_number: int = 0

    @contextmanager
    def begin(self) -> Iterator[Transaction]:
        if self._open is not None:
            raise RuntimeError(f"transaction #{self._open.number} is still open")
        self._last_number += 1
        transaction: Transaction = Transaction(self._last_number, self._connection)
        self._connection.execute("BEGIN IMMEDIATE")
        self._open = transaction
        _log.debug("begin tx#%d", transaction.number)
        try:
            yield transaction
        except BaseException:
            self._connection.execute("ROLLBACK")
            dropped: int = transaction.discard_after_commit()
            _log.debug("rollback tx#%d (dropped %d after-commit callbacks)", transaction.number, dropped)
            raise
        else:
            self._connection.execute("COMMIT")
            _log.debug("commit tx#%d", transaction.number)
            transaction.run_after_commit()
        finally:
            self._open = None
