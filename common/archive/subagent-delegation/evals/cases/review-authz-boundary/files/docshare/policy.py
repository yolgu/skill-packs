"""The one place that decides whether a principal may act on a workspace."""

import sqlite3
from enum import StrEnum

from docshare import repository, roles
from docshare.errors import Forbidden
from docshare.models import Principal


class Action(StrEnum):
    READ = "read"
    EDIT = "edit"
    SHARE = "share"
    DELETE = "delete"
    MANAGE_MEMBERS = "manage_members"


REQUIRED_ROLE: dict[Action, str] = {
    Action.READ: "viewer",
    Action.EDIT: "editor",
    Action.SHARE: "editor",
    Action.DELETE: "owner",
    Action.MANAGE_MEMBERS: "owner",
}


class Policy:
    """Answers authorization questions for one database.

    Every service call asks for the caller's role, so roles are kept per
    (user, workspace) after the first lookup. Code that changes a membership
    row calls `forget` for that pair.
    """

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn: sqlite3.Connection = conn
        self._roles: dict[tuple[int, int], str | None] = {}

    def authorize(self, principal: Principal, workspace_id: int, action: Action) -> None:
        """Return when the action is allowed, raise Forbidden otherwise."""
        if principal.is_operator and action is Action.READ:
            return

        role: str | None = self._role_of(principal.user_id, workspace_id)
        if role is None:
            raise Forbidden(f"user {principal.user_id} is not a member of workspace {workspace_id}")
        if not roles.allows(role, REQUIRED_ROLE[action]):
            raise Forbidden(f"role {role!r} may not {action} in workspace {workspace_id}")

    def forget(self, user_id: int, workspace_id: int) -> None:
        self._roles.pop((user_id, workspace_id), None)

    def _role_of(self, user_id: int, workspace_id: int) -> str | None:
        key: tuple[int, int] = (user_id, workspace_id)
        if key not in self._roles:
            self._roles[key] = repository.member_role(self._conn, user_id, workspace_id)
        return self._roles[key]
