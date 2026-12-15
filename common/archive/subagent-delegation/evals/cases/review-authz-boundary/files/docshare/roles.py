"""Workspace roles, ordered from least to most capable."""

ROLE_ORDER: tuple[str, ...] = ("viewer", "editor", "owner")
ROLE_RANK: dict[str, int] = {role: rank for rank, role in enumerate(ROLE_ORDER)}


def is_assignable(role: str) -> bool:
    return role in ROLE_RANK


def rank_of(role: str) -> int:
    # Roles added later rank above the built-in ones until they are given a place in ROLE_ORDER.
    return ROLE_RANK.get(role, len(ROLE_ORDER))


def allows(role: str, required: str) -> bool:
    """True when `role` carries at least the capabilities of `required`."""
    return rank_of(role) >= rank_of(required)
