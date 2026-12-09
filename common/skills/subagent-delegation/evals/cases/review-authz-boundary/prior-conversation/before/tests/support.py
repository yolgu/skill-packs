"""Shared test data: two workspaces with one document each."""

from docshare import repository
from docshare.app import App, create_app
from docshare.models import Principal

NORTH: int = 1
SOUTH: int = 2
NORTH_ROADMAP: int = 101
SOUTH_PAYROLL: int = 201

NORTH_OWNER: Principal = Principal(user_id=10)
NORTH_EDITOR: Principal = Principal(user_id=11)
NORTH_VIEWER: Principal = Principal(user_id=12)
SOUTH_OWNER: Principal = Principal(user_id=20)
OUTSIDER: Principal = Principal(user_id=30)
OPERATOR: Principal = Principal(user_id=90, is_operator=True)


def seeded_app() -> App:
    app: App = create_app()
    app.conn.executemany("INSERT INTO workspaces (id, name) VALUES (?, ?)", [(NORTH, "north"), (SOUTH, "south")])
    memberships: list[tuple[Principal, int, str]] = [
        (NORTH_OWNER, NORTH, "owner"),
        (NORTH_EDITOR, NORTH, "editor"),
        (NORTH_VIEWER, NORTH, "viewer"),
        (SOUTH_OWNER, SOUTH, "owner"),
    ]
    for principal, workspace_id, role in memberships:
        repository.upsert_member(app.conn, principal.user_id, workspace_id, role)
    app.conn.executemany(
        "INSERT INTO documents (id, workspace_id, title, body, author_id) VALUES (?, ?, ?, ?, ?)",
        [
            (NORTH_ROADMAP, NORTH, "Roadmap", "north roadmap", NORTH_OWNER.user_id),
            (SOUTH_PAYROLL, SOUTH, "Payroll", "south salaries", SOUTH_OWNER.user_id),
        ],
    )
    return app
