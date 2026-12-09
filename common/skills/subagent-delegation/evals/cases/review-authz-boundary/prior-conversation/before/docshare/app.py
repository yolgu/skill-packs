"""The handle every service function receives."""

import sqlite3
from dataclasses import dataclass

from docshare.db import connect


@dataclass
class App:
    conn: sqlite3.Connection


def create_app(path: str = ":memory:") -> App:
    return App(conn=connect(path))
