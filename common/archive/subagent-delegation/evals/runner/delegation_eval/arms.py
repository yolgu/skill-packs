"""The configurations a case is run under."""

from enum import StrEnum


class Arm(StrEnum):
    NO_SKILL = "no_skill"
    NEW_SKILL = "new_skill"
    NO_DELEGATION = "no_delegation"

    @property
    def includes_skill(self) -> bool:
        return self is Arm.NEW_SKILL

    @property
    def allows_delegation(self) -> bool:
        """The control arm is a single agent: same environment, delegation tool removed."""
        return self is not Arm.NO_DELEGATION
