"""What an evaluation case is, independent of how its folder is written."""

import os
from collections.abc import Mapping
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


SEARCH_PATH_VARIABLE: str = "PATH"


@dataclass(frozen=True)
class CaseEnvironment:
    """What a case's own tools need from this machine, the same for the session and for grading.

    A past task's tests run in an interpreter or a build tool kept outside the work tree, so the
    session can run them while it works and the grading script runs the hidden ones the same way.
    """

    path_entries: tuple[Path, ...]
    variables: Mapping[str, str]

    def applied_to(self, base: Mapping[str, str]) -> dict[str, str]:
        """The base environment with this case's tools found first and its variables set."""
        environment: dict[str, str] = {**base, **self.variables}
        search_path: list[str] = [str(entry) for entry in self.path_entries]
        if not search_path:
            return environment
        if SEARCH_PATH_VARIABLE in base:
            search_path.append(base[SEARCH_PATH_VARIABLE])
        environment[SEARCH_PATH_VARIABLE] = os.pathsep.join(search_path)
        return environment


NO_EXTRA_ENVIRONMENT: CaseEnvironment = CaseEnvironment(path_entries=(), variables={})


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
    environment: CaseEnvironment

    @property
    def files_dir(self) -> Path:
        return self.directory / FILES_DIR_NAME
