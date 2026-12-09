"""Workspace membership management. Only owners manage members."""

from docshare import repository, roles
from docshare.app import App
from docshare.errors import NotFound
from docshare.models import Member, Principal
from docshare.policy import Action

SUSPENDED_ROLE: str = "suspended"


def _require_owner(app: App, principal: Principal, workspace_id: int) -> None:
    app.policy.authorize(principal, workspace_id, Action.MANAGE_MEMBERS)


def _require_existing(app: App, user_id: int, workspace_id: int) -> None:
    if repository.member_role(app.conn, user_id, workspace_id) is None:
        raise NotFound(f"user {user_id} is not a member of workspace {workspace_id}")


def add_member(app: App, principal: Principal, workspace_id: int, user_id: int, role: str) -> None:
    _require_owner(app, principal, workspace_id)
    if not roles.is_assignable(role):
        raise ValueError(f"unknown role {role!r}")
    repository.upsert_member(app.conn, user_id, workspace_id, role)
    app.policy.forget(user_id, workspace_id)


def change_role(app: App, principal: Principal, workspace_id: int, user_id: int, role: str) -> None:
    _require_owner(app, principal, workspace_id)
    _require_existing(app, user_id, workspace_id)
    if not roles.is_assignable(role):
        raise ValueError(f"unknown role {role!r}")
    repository.upsert_member(app.conn, user_id, workspace_id, role)
    app.policy.forget(user_id, workspace_id)


def suspend_member(app: App, principal: Principal, workspace_id: int, user_id: int) -> None:
    """Suspended members keep their row so an owner can restore them with change_role.

    Until then they have no access to the workspace.
    """
    _require_owner(app, principal, workspace_id)
    _require_existing(app, user_id, workspace_id)
    repository.upsert_member(app.conn, user_id, workspace_id, SUSPENDED_ROLE)
    app.policy.forget(user_id, workspace_id)


def list_members(app: App, principal: Principal, workspace_id: int) -> list[Member]:
    _require_owner(app, principal, workspace_id)
    return repository.list_members(app.conn, workspace_id)


def remove_member(app: App, principal: Principal, workspace_id: int, user_id: int) -> None:
    _require_owner(app, principal, workspace_id)
    _require_existing(app, user_id, workspace_id)
    repository.delete_member(app.conn, user_id, workspace_id)
