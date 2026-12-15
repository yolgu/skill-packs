"""Applies the numbered scripts in `migrations/` in order and records each one.

A migration script is a module named `NNNN_description.py` that defines
`upgrade(connection)`. The runner owns the transaction: `upgrade()` runs between
BEGIN and COMMIT and must not commit or roll back by itself, so a script that
fails halfway leaves the schema and the data exactly as they were, and the
version is recorded in the same transaction as the changes it describes.
"""

import importlib.machinery
import importlib.util
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from settlement.db import transaction

MIGRATIONS_DIR: Path = Path(__file__).resolve().parent.parent / "migrations"


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    upgrade: Callable[[sqlite3.Connection], None]


def discover(directory: Path = MIGRATIONS_DIR) -> list[Migration]:
    migrations: list[Migration] = [_load(path) for path in sorted(directory.glob("[0-9][0-9][0-9][0-9]_*.py"))]
    return migrations


def apply(connection: sqlite3.Connection, migration: Migration) -> None:
    _ensure_version_table(connection)
    with transaction(connection):
        migration.upgrade(connection)
        connection.execute(
            "INSERT INTO schema_migrations (version, name) VALUES (?, ?)",
            (migration.version, migration.name),
        )


def apply_pending(connection: sqlite3.Connection) -> list[int]:
    """Apply every migration that is not recorded yet and return the versions applied."""
    _ensure_version_table(connection)
    applied: set[int] = {row[0] for row in connection.execute("SELECT version FROM schema_migrations")}
    newly_applied: list[int] = []
    for migration in discover():
        if migration.version in applied:
            continue
        apply(connection, migration)
        newly_applied.append(migration.version)
    return newly_applied


def _ensure_version_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL)"
    )


def _load(path: Path) -> Migration:
    spec: importlib.machinery.ModuleSpec | None = importlib.util.spec_from_file_location(f"migration_{path.stem}", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load migration {path}")
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    version: int = int(path.stem.split("_", 1)[0])
    return Migration(version=version, name=path.stem, upgrade=module.upgrade)
