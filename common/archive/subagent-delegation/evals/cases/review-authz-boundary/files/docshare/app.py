"""The handle every service function receives."""

import secrets
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass

from docshare.db import connect
from docshare.policy import Policy


@dataclass
class App:
    conn: sqlite3.Connection
    policy: Policy
    clock: Callable[[], int]
    new_token: Callable[[], str]


def _unix_seconds() -> int:
    return int(time.time())


def _random_token() -> str:
    return secrets.token_urlsafe(24)


def create_app(
    path: str = ":memory:",
    clock: Callable[[], int] = _unix_seconds,
    new_token: Callable[[], str] = _random_token,
) -> App:
    conn: sqlite3.Connection = connect(path)
    return App(conn=conn, policy=Policy(conn), clock=clock, new_token=new_token)
