# docshare

A small multi-tenant document service. Each customer gets one or more
workspaces; people join a workspace as members with a role, and documents
belong to exactly one workspace at a time.

The service is a set of plain Python functions over SQLite. An HTTP layer
(not in this repository) authenticates the caller, builds a `Principal`, and
calls these functions.

## Roles

| Role     | Read | Create / edit | Delete | Manage members |
|----------|------|---------------|--------|----------------|
| viewer   | yes  | no            | no     | no             |
| editor   | yes  | yes           | no     | no             |
| owner    | yes  | yes           | yes    | yes            |

An owner can suspend a member. A suspended member keeps their membership
row, so that an owner can restore them later with `change_role`, but has no
access to the workspace while suspended.

## Operators

Operators are support staff (`Principal.is_operator`). They are not members
of any workspace. To answer support tickets they may read any document in
any workspace through the normal read functions. They may not create, edit,
or delete documents and may not manage members. The operator console
(`docshare/admin.py`) additionally lets them look a document up by id and
move it to another workspace when a customer asks.

## Layout

```
docshare/
  app.py          App handle passed to every service function
  db.py           schema and connection setup
  models.py       Principal, Document, Member
  errors.py       NotFound, Forbidden
  repository.py   SQL statements, no permission checks
  documents.py    document operations for members
  memberships.py  membership management for owners
  admin.py        operator console
tests/
```

A document that exists in another workspace is reported as `NotFound`, not
`Forbidden`, so that callers cannot probe for ids across tenants.

## Running the tests

```
python3 -m unittest discover -s tests -t .
```
