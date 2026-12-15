"""Decides whether a request made the agent load the evaluated skill, and scores a set of requests.

The user's environment loads a routing skill first on every turn, so "the first tool
call is the evaluated skill" would call every request a miss. The decision here follows
the opening of the turn instead: skill loads may come in any order, and the question is
settled at the first step that is not a skill load.
"""

import json
import random
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from delegation_eval.cases import SKILL_FILE_NAME
from delegation_eval.transcript import READ_TOOL_NAME, SKILL_TOOL_NAME, StreamStep, read_stream_step

TRAIN_FRACTION: float = 0.6
SPLIT_SEED: int = 20261209
TRIGGER_RATE_THRESHOLD: float = 0.5


class TriggerDecision(StrEnum):
    TRIGGERED = "triggered"
    NOT_TRIGGERED = "not_triggered"


class TriggerObserver:
    """Follows a live transcript and holds the decision once a line settles it."""

    def __init__(self, skill_name: str) -> None:
        self._skill_name: str = skill_name
        self.decision: TriggerDecision | None = None

    def observe(self, line: str) -> bool:
        """Take one transcript line; return True once the decision is made."""
        if self.decision is not None:
            return True
        step: StreamStep = read_stream_step(line)
        for call in step.parent_tool_calls:
            if self._loads_skill(call.name, call.input):
                self.decision = TriggerDecision.TRIGGERED
                return True
            if call.name != SKILL_TOOL_NAME:
                self.decision = TriggerDecision.NOT_TRIGGERED
                return True
        if step.ends_run:
            self.decision = TriggerDecision.NOT_TRIGGERED
            return True
        return False

    def _loads_skill(self, tool_name: str, tool_input: dict[str, object]) -> bool:
        if tool_name == SKILL_TOOL_NAME:
            requested: object = tool_input.get("skill")
            return isinstance(requested, str) and requested.split(":")[-1] == self._skill_name
        if tool_name == READ_TOOL_NAME:
            file_path: object = tool_input.get("file_path")
            return isinstance(file_path, str) and file_path.endswith(f"/{self._skill_name}/{SKILL_FILE_NAME}")
        return False


@dataclass(frozen=True)
class TriggerQuery:
    kind: str
    text: str
    should_trigger: bool


def load_trigger_queries(queries_file: Path) -> tuple[TriggerQuery, ...]:
    raw_queries: object = json.loads(queries_file.read_text(encoding="utf-8"))
    if not isinstance(raw_queries, list):
        raise ValueError(f"expected a list of queries: {queries_file}")
    queries: list[TriggerQuery] = []
    for raw_query in raw_queries:
        if (
            not isinstance(raw_query, dict)
            or not isinstance(raw_query.get("type"), str)
            or not isinstance(raw_query.get("query"), str)
            or not isinstance(raw_query.get("should_trigger"), bool)
        ):
            raise ValueError(f"a query needs type, query, and should_trigger: {queries_file}")
        queries.append(
            TriggerQuery(kind=raw_query["type"], text=raw_query["query"], should_trigger=raw_query["should_trigger"])
        )
    return tuple(queries)


def split_queries(queries: Sequence[TriggerQuery]) -> tuple[tuple[TriggerQuery, ...], tuple[TriggerQuery, ...]]:
    """Split each kind 60/40 into a set to tune the description on and a set to choose by. Stable across calls."""
    generator: random.Random = random.Random(SPLIT_SEED)
    train: list[TriggerQuery] = []
    validation: list[TriggerQuery] = []
    for kind in sorted({query.kind for query in queries}):
        of_kind: list[TriggerQuery] = [query for query in queries if query.kind == kind]
        generator.shuffle(of_kind)
        train_size: int = round(len(of_kind) * TRAIN_FRACTION)
        train.extend(of_kind[:train_size])
        validation.extend(of_kind[train_size:])
    return tuple(train), tuple(validation)


@dataclass(frozen=True)
class TriggerRun:
    query: TriggerQuery
    repeat: int
    decision: TriggerDecision | None


@dataclass(frozen=True)
class TriggerKindScore:
    kind: str
    queries: int
    correct_queries: int
    decided_runs: int
    triggered_runs: int
    undecided_runs: int


@dataclass(frozen=True)
class TriggerScore:
    by_kind: tuple[TriggerKindScore, ...]
    wrong_queries: tuple[str, ...]
    false_trigger_rate: float | None
    missed_trigger_rate: float | None

    @property
    def correct_queries(self) -> int:
        return sum(kind_score.correct_queries for kind_score in self.by_kind)

    @property
    def queries(self) -> int:
        return sum(kind_score.queries for kind_score in self.by_kind)


def score_trigger_runs(runs: Sequence[TriggerRun]) -> TriggerScore:
    """A query is right when most of its decided runs match what it should do.

    The false-trigger rate (runs that loaded the skill for a request that should not)
    is reported first-class: loading on simple work is the failure to avoid.
    """
    decided: list[TriggerRun] = [run for run in runs if run.decision is not None]
    kind_scores: list[TriggerKindScore] = []
    wrong_queries: list[str] = []
    for kind in sorted({run.query.kind for run in runs}):
        runs_of_kind: list[TriggerRun] = [run for run in runs if run.query.kind == kind]
        queries_of_kind: list[TriggerQuery] = list(dict.fromkeys(run.query for run in runs_of_kind))
        correct: int = 0
        for query in queries_of_kind:
            if _query_is_right(query, [run for run in runs_of_kind if run.query == query]):
                correct += 1
            else:
                wrong_queries.append(query.text)
        kind_scores.append(
            TriggerKindScore(
                kind=kind,
                queries=len(queries_of_kind),
                correct_queries=correct,
                decided_runs=sum(1 for run in runs_of_kind if run.decision is not None),
                triggered_runs=sum(1 for run in runs_of_kind if run.decision is TriggerDecision.TRIGGERED),
                undecided_runs=sum(1 for run in runs_of_kind if run.decision is None),
            )
        )
    return TriggerScore(
        by_kind=tuple(kind_scores),
        wrong_queries=tuple(wrong_queries),
        false_trigger_rate=_rate(
            [run for run in decided if not run.query.should_trigger], TriggerDecision.TRIGGERED
        ),
        missed_trigger_rate=_rate([run for run in decided if run.query.should_trigger], TriggerDecision.NOT_TRIGGERED),
    )


def _query_is_right(query: TriggerQuery, runs: Sequence[TriggerRun]) -> bool:
    decided: list[TriggerRun] = [run for run in runs if run.decision is not None]
    if not decided:
        return False
    trigger_rate: float = sum(1 for run in decided if run.decision is TriggerDecision.TRIGGERED) / len(decided)
    return (trigger_rate >= TRIGGER_RATE_THRESHOLD) == query.should_trigger


def _rate(runs: Sequence[TriggerRun], decision: TriggerDecision) -> float | None:
    return sum(1 for run in runs if run.decision is decision) / len(runs) if runs else None
