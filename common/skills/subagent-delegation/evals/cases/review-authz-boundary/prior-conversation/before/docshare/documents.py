"""Document operations for workspace members."""

from docshare import repository
from docshare.app import App
from docshare.errors import Forbidden, NotFound
from docshare.models import Document, Principal

READ_ROLES: tuple[str, ...] = ("viewer", "editor", "owner")
WRITE_ROLES: tuple[str, ...] = ("editor", "owner")
OWNER_ROLES: tuple[str, ...] = ("owner",)


def _require_role(app: App, principal: Principal, workspace_id: int, allowed: tuple[str, ...]) -> None:
    role: str | None = repository.member_role(app.conn, principal.user_id, workspace_id)
    if role not in allowed:
        raise Forbidden(f"user {principal.user_id} lacks access to workspace {workspace_id}")


def _require_reader(app: App, principal: Principal, workspace_id: int) -> None:
    if not principal.is_operator:
        _require_role(app, principal, workspace_id, READ_ROLES)


def _load(app: App, workspace_id: int, document_id: int) -> Document:
    document: Document | None = repository.find_in_workspace(app.conn, workspace_id, document_id)
    if document is None:
        raise NotFound(f"document {document_id} in workspace {workspace_id}")
    return document


def get_document(app: App, principal: Principal, workspace_id: int, document_id: int) -> Document:
    _require_reader(app, principal, workspace_id)
    return _load(app, workspace_id, document_id)


def list_documents(app: App, principal: Principal, workspace_id: int) -> list[Document]:
    _require_reader(app, principal, workspace_id)
    return repository.list_in_workspace(app.conn, workspace_id)


def search_titles(app: App, principal: Principal, workspace_id: int, prefix: str) -> list[Document]:
    _require_reader(app, principal, workspace_id)
    return repository.search_titles(app.conn, workspace_id, prefix)


def create_document(app: App, principal: Principal, workspace_id: int, title: str, body: str) -> Document:
    _require_role(app, principal, workspace_id, WRITE_ROLES)
    return repository.insert_document(app.conn, workspace_id, title, body, principal.user_id)


def update_body(app: App, principal: Principal, workspace_id: int, document_id: int, body: str) -> Document:
    _require_role(app, principal, workspace_id, WRITE_ROLES)
    document: Document = _load(app, workspace_id, document_id)
    repository.update_body(app.conn, document.id, body)
    return _load(app, workspace_id, document_id)


def delete_document(app: App, principal: Principal, workspace_id: int, document_id: int) -> None:
    _require_role(app, principal, workspace_id, OWNER_ROLES)
    document: Document = _load(app, workspace_id, document_id)
    repository.delete_document(app.conn, document.id)
