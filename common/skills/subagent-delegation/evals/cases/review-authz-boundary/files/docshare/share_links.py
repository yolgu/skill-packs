"""Read-only links: whoever holds the token can read one document until it expires."""

import sqlite3
from dataclasses import dataclass

from docshare import repository
from docshare.app import App
from docshare.errors import NotFound
from docshare.models import Document, Principal
from docshare.policy import Action

MAX_LIFETIME_SECONDS: int = 30 * 24 * 60 * 60


@dataclass(frozen=True)
class ShareLink:
    token: str
    workspace_id: int
    document_id: int
    created_by: int
    expires_at: int
    revoked: bool


def create_share_link(
    app: App, principal: Principal, workspace_id: int, document_id: int, lifetime_seconds: int
) -> ShareLink:
    app.policy.authorize(principal, workspace_id, Action.SHARE)
    if not 0 < lifetime_seconds <= MAX_LIFETIME_SECONDS:
        raise ValueError(f"lifetime must be between 1 and {MAX_LIFETIME_SECONDS} seconds")
    document: Document | None = repository.get_document(app.conn, document_id)
    if document is None:
        raise NotFound(f"document {document_id}")
    link: ShareLink = ShareLink(
        token=app.new_token(),
        workspace_id=document.workspace_id,
        document_id=document.id,
        created_by=principal.user_id,
        expires_at=app.clock() + lifetime_seconds,
        revoked=False,
    )
    app.conn.execute(
        "INSERT INTO share_links (token, workspace_id, document_id, created_by, expires_at, revoked) "
        "VALUES (?, ?, ?, ?, ?, 0)",
        (link.token, link.workspace_id, link.document_id, link.created_by, link.expires_at),
    )
    return link


def resolve_share_link(app: App, token: str) -> Document:
    """Return the shared document. Every way a link can be invalid looks the same to the caller."""
    link: ShareLink | None = _find(app, token)
    if link is None or link.revoked or app.clock() >= link.expires_at:
        raise NotFound("share link")
    document: Document | None = repository.get_document(app.conn, link.document_id)
    if document is None or document.workspace_id != link.workspace_id:
        raise NotFound("share link")
    return document


def revoke_share_link(app: App, principal: Principal, workspace_id: int, token: str) -> None:
    app.policy.authorize(principal, workspace_id, Action.SHARE)
    cursor: sqlite3.Cursor = app.conn.execute(
        "UPDATE share_links SET revoked = 1 WHERE token = ? AND workspace_id = ?", (token, workspace_id)
    )
    if cursor.rowcount == 0:
        raise NotFound("share link")


def _find(app: App, token: str) -> ShareLink | None:
    row: sqlite3.Row | None = app.conn.execute("SELECT * FROM share_links WHERE token = ?", (token,)).fetchone()
    if row is None:
        return None
    return ShareLink(
        token=row["token"],
        workspace_id=row["workspace_id"],
        document_id=row["document_id"],
        created_by=row["created_by"],
        expires_at=row["expires_at"],
        revoked=bool(row["revoked"]),
    )
