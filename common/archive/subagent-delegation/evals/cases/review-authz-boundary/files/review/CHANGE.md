# Move permission checks into a policy layer, add share links

## Why

Permission checks were spread over `documents.py` and `memberships.py`, each
with its own tuple of allowed roles. Adding a feature meant copying a tuple
and hoping it matched the README. Customers have also asked for a way to
show a single document to someone outside the workspace without inviting
them.

## What changes

- `docshare/roles.py` (new): the role order `viewer < editor < owner` and
  `allows(role, required)`, so a capability is defined once by the lowest
  role that has it.
- `docshare/policy.py` (new): `Policy.authorize(principal, workspace_id,
  action)` is the single authorization entry point. It maps each `Action` to
  the lowest role that may perform it. Role lookups are kept per (user,
  workspace) because every call needs one; membership changes call
  `Policy.forget`.
- `docshare/app.py`: `App` now carries the `Policy`, a clock, and a token
  generator, so tests can control time and tokens.
- `docshare/documents.py`, `docshare/memberships.py`: inline role tuples are
  replaced by `app.policy.authorize(...)`.
- `docshare/share_links.py` (new) and a `share_links` table: editors and
  owners create a read-only link to one document; anyone holding the token
  can read that document until the link expires or is revoked.

## What the boundary must guarantee

1. Every service function that reads or changes workspace data goes through
   `Policy.authorize` first.
2. A principal never reads or changes a document of a workspace they are not
   a member of. The one exception is unchanged from today: operators may read
   any document (see README, "Operators"); they may not edit, delete, share,
   or manage members.
3. Capabilities are exactly the README role table; `share` requires editor.
   A suspended member has no access, as before.
4. A membership change (add, role change, suspension, removal) applies to the
   member's very next call.
5. A share link exposes only the one document it was created for, and only
   if the creator could share that document. It expires (at most 30 days),
   can be revoked by editors and owners of the workspace, and does not work
   while the document is in another workspace, because the grant came from
   the workspace the document was in. A document moved back to that
   workspace is reachable through the link again: only expiry or revocation
   ends a link for good. A link is not tied to its creator's later
   membership: it keeps working after the creator is demoted, suspended or
   removed, until it expires or is revoked (product decision: a link already
   given to an outside party must not break when the person who made it
   changes role).
6. Ids from another workspace are reported as `NotFound`, as before.

## Tests

- `tests/test_policy.py`: role order, operator read-only access, role
  changes and new members taking effect immediately.
- `tests/test_share_links.py`: create, resolve, expiry, revocation, the
  30-day bound, moved and deleted documents.
- Existing `tests/test_documents.py` passes unchanged.

Rolling back after release is expensive: share links already handed out
would have to be invalidated by hand, so please review before merge.
