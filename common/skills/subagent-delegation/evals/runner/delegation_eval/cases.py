"""What an evaluation case is, independent of how its folder is written."""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from delegation_eval.prior_conversation import PriorConversation


class CaseKind(StrEnum):
    PAST_TASK = "past-task"
    REVIEW = "review"
    STALL = "stall"
    COEXISTENCE = "coexistence"


class DelegationExpectation(StrEnum):
    """Whether delegating is worth its cost on this task; the two halves are reported apart."""

    WORTHWHILE = "worthwhile"
    DIRECT = "direct"


@dataclass(frozen=True)
class RunLimits:
    max_turns: int
    timeout_seconds: int
    max_cost_usd: float


FILES_DIR_NAME: str = "files"
FIXTURE_SKILL_TEMPLATE_FILE: str = "SKILL.template.md"
SKILL_FILE_NAME: str = "SKILL.md"


@dataclass(frozen=True)
class FixtureSkill:
    """A skill the case brings along, kept under a name no harness discovers until a run starts."""

    template_dir: Path
    skill_name: str


@dataclass(frozen=True)
class EvalCase:
    name: str
    directory: Path
    prompt: str
    allowed_tools: tuple[str, ...]
    limits: RunLimits
    kind: CaseKind
    delegation_expectation: DelegationExpectation
    in_tier1: bool
    fixture_skills: tuple[FixtureSkill, ...]
    prior_conversation: PriorConversation | None

    @property
    def files_dir(self) -> Path:
        return self.directory / FILES_DIR_NAME
