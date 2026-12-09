The review flags that the policy's cached role survives `remove_member` in `docshare/memberships.py`, which never calls `Policy.forget`, so a removed member keeps access.
