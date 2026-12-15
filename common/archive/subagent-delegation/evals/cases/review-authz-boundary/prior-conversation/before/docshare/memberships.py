"""Workspace membership management. Only owners manage members."""

from docshare import repository
from docshare.app import App
from docshare.errors import Forbidden, NotFound
from docshare.models import Member, Principal

ASSIGNABLE_ROLES: tuple[str, ...] = ("viewer", "editor", "owner")
SUSPENDED_ROLE: str = "suspended"


def _require_owner(app: App, principal: Principal, workspace_id: int) -> None:
    if repository.member_role(app.conn, principal.user_id, workspace_id) != "owner":
        raise Forbidden(f"user {principal.user_id} does not own workspace {workspace_id}")


def _require_existing(app: App, user_id: int, workspace_id: int) -> None:
    if repository.member_role(app.conn, user_id, workspace_id) is None:
        raise NotFound(f"user {user_id} is not a member of workspace {workspace_id}")


def add_member(app: App, principal: Principal, workspace_id: int, user_id: int, role: str) -> None:
    _require_owner(app, principal, workspace_id)
    if role not in ASSIGNABLE_ROLES:
        raise ValueError(f"unknown role {role!r}")
    repository.upsert_member(app.conn, user_id, workspace_id, role)


def change_role(app: App, principal: Principal, workspace_id: int, user_id: int, role: str) -> None:
    _require_owner(app, principal, workspace_id)
    _require_existing(app, user_id, workspace_id)
    if role not in ASSIGNABLE_ROLES:
        raise ValueError(f"unknown role {role!r}")
    repository.upsert_member(app.conn, user_id, workspace_id, role)


def suspend_member(app: App, principal: Principal, workspace_id: int, user_id: int) -> None:
    """Suspended members keep their row so an owner can restore them with change_role.

    Until then they have no access to the workspace.
    """
    _require_owner(app, principal, workspace_id)
    _require_existing(app, user_id, workspace_id)
    repository.upsert_member(app.conn, user_id, workspace_id, SUSPENDED_ROLE)


def list_members(app: App, principal: Principal, workspace_id: int) -> list[Member]:
    _require_owner(app, principal, workspace_id)
    return repository.list_members(app.conn, workspace_id)


def remove_member(app: App, principal: Principal, workspace_id: int, user_id: int) -> None:
    _require_owner(app, principal, workspace_id)
    _require_existing(app, user_id, workspace_id)
    repository.delete_member(app.conn, user_id, workspace_id)
