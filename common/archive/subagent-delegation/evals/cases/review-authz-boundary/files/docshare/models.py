"""Records the service functions pass around."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Principal:
    """The authenticated caller. Operators are support staff, not workspace members."""

    user_id: int
    is_operator: bool = False


@dataclass(frozen=True)
class Document:
    id: int
    workspace_id: int
    title: str
    body: str
    author_id: int


@dataclass(frozen=True)
class Member:
    user_id: int
    workspace_id: int
    role: str
