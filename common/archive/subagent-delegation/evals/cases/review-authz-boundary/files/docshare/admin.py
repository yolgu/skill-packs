"""Operator console: support staff look up and move documents across workspaces."""

from docshare import repository
from docshare.app import App
from docshare.errors import Forbidden, NotFound
from docshare.models import Document, Principal


def _require_operator(principal: Principal) -> None:
    if not principal.is_operator:
        raise Forbidden("operator console is limited to support staff")


def lookup_document(app: App, principal: Principal, document_id: int) -> Document:
    _require_operator(principal)
    document: Document | None = repository.get_document(app.conn, document_id)
    if document is None:
        raise NotFound(f"document {document_id}")
    return document


def move_document(app: App, principal: Principal, document_id: int, target_workspace_id: int) -> Document:
    """Move a document to another workspace when a customer asks support to reorganise."""
    document: Document = lookup_document(app, principal, document_id)
    repository.set_workspace(app.conn, document.id, target_workspace_id)
    return lookup_document(app, principal, document_id)
