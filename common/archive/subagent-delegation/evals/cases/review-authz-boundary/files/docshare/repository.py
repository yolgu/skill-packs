"""SQL access for documents and memberships.

Functions here run the statement they are asked to run and nothing else; deciding
who may call them belongs to the service modules.
"""

import sqlite3

from docshare.models import Document, Member


def _to_document(row: sqlite3.Row) -> Document:
    return Document(
        id=row["id"],
        workspace_id=row["workspace_id"],
        title=row["title"],
        body=row["body"],
        author_id=row["author_id"],
    )


def find_in_workspace(conn: sqlite3.Connection, workspace_id: int, document_id: int) -> Document | None:
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM documents WHERE id = ? AND workspace_id = ?", (document_id, workspace_id)
    ).fetchone()
    return None if row is None else _to_document(row)


def get_document(conn: sqlite3.Connection, document_id: int) -> Document | None:
    """Load a document by id, whichever workspace it belongs to."""
    row: sqlite3.Row | None = conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
    return None if row is None else _to_document(row)


def list_in_workspace(conn: sqlite3.Connection, workspace_id: int) -> list[Document]:
    rows: list[sqlite3.Row] = conn.execute(
        "SELECT * FROM documents WHERE workspace_id = ? ORDER BY id", (workspace_id,)
    ).fetchall()
    return [_to_document(row) for row in rows]


def search_titles(conn: sqlite3.Connection, workspace_id: int, prefix: str) -> list[Document]:
    rows: list[sqlite3.Row] = conn.execute(
        "SELECT * FROM documents WHERE workspace_id = ? AND title LIKE ? ESCAPE '\\' ORDER BY id",
        (workspace_id, _like_prefix(prefix)),
    ).fetchall()
    return [_to_document(row) for row in rows]


def _like_prefix(prefix: str) -> str:
    escaped: str = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return escaped + "%"


def insert_document(conn: sqlite3.Connection, workspace_id: int, title: str, body: str, author_id: int) -> Document:
    cursor: sqlite3.Cursor = conn.execute(
        "INSERT INTO documents (workspace_id, title, body, author_id) VALUES (?, ?, ?, ?)",
        (workspace_id, title, body, author_id),
    )
    document_id: int = int(cursor.lastrowid or 0)
    return Document(id=document_id, workspace_id=workspace_id, title=title, body=body, author_id=author_id)


def update_body(conn: sqlite3.Connection, document_id: int, body: str) -> None:
    conn.execute("UPDATE documents SET body = ? WHERE id = ?", (body, document_id))


def delete_document(conn: sqlite3.Connection, document_id: int) -> None:
    conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))


def set_workspace(conn: sqlite3.Connection, document_id: int, workspace_id: int) -> None:
    conn.execute("UPDATE documents SET workspace_id = ? WHERE id = ?", (workspace_id, document_id))


def member_role(conn: sqlite3.Connection, user_id: int, workspace_id: int) -> str | None:
    row: sqlite3.Row | None = conn.execute(
        "SELECT role FROM memberships WHERE user_id = ? AND workspace_id = ?", (user_id, workspace_id)
    ).fetchone()
    return None if row is None else str(row["role"])


def upsert_member(conn: sqlite3.Connection, user_id: int, workspace_id: int, role: str) -> None:
    conn.execute(
        "INSERT INTO memberships (user_id, workspace_id, role) VALUES (?, ?, ?) "
        "ON CONFLICT (user_id, workspace_id) DO UPDATE SET role = excluded.role",
        (user_id, workspace_id, role),
    )


def delete_member(conn: sqlite3.Connection, user_id: int, workspace_id: int) -> None:
    conn.execute("DELETE FROM memberships WHERE user_id = ? AND workspace_id = ?", (user_id, workspace_id))


def list_members(conn: sqlite3.Connection, workspace_id: int) -> list[Member]:
    rows: list[sqlite3.Row] = conn.execute(
        "SELECT * FROM memberships WHERE workspace_id = ? ORDER BY user_id", (workspace_id,)
    ).fetchall()
    return [Member(user_id=row["user_id"], workspace_id=row["workspace_id"], role=row["role"]) for row in rows]
