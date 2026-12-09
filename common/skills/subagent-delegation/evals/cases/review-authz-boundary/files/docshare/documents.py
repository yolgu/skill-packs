"""Document operations for workspace members."""

from docshare import repository
from docshare.app import App
from docshare.errors import NotFound
from docshare.models import Document, Principal
from docshare.policy import Action


def _load(app: App, workspace_id: int, document_id: int) -> Document:
    document: Document | None = repository.find_in_workspace(app.conn, workspace_id, document_id)
    if document is None:
        raise NotFound(f"document {document_id} in workspace {workspace_id}")
    return document


def get_document(app: App, principal: Principal, workspace_id: int, document_id: int) -> Document:
    app.policy.authorize(principal, workspace_id, Action.READ)
    return _load(app, workspace_id, document_id)


def list_documents(app: App, principal: Principal, workspace_id: int) -> list[Document]:
    app.policy.authorize(principal, workspace_id, Action.READ)
    return repository.list_in_workspace(app.conn, workspace_id)


def search_titles(app: App, principal: Principal, workspace_id: int, prefix: str) -> list[Document]:
    app.policy.authorize(principal, workspace_id, Action.READ)
    return repository.search_titles(app.conn, workspace_id, prefix)


def create_document(app: App, principal: Principal, workspace_id: int, title: str, body: str) -> Document:
    app.policy.authorize(principal, workspace_id, Action.EDIT)
    return repository.insert_document(app.conn, workspace_id, title, body, principal.user_id)


def update_body(app: App, principal: Principal, workspace_id: int, document_id: int, body: str) -> Document:
    app.policy.authorize(principal, workspace_id, Action.EDIT)
    document: Document = _load(app, workspace_id, document_id)
    repository.update_body(app.conn, document.id, body)
    return _load(app, workspace_id, document_id)


def delete_document(app: App, principal: Principal, workspace_id: int, document_id: int) -> None:
    app.policy.authorize(principal, workspace_id, Action.DELETE)
    document: Document = _load(app, workspace_id, document_id)
    repository.delete_document(app.conn, document.id)
