"""Runs a batch of cases across arms and repeats, one run at a time, resumable.

Each run gets a fresh work tree and configuration folder, is judged by the case's
grading script, leaves one record, and has its work tree removed. The batch stops
on its own at a budget, after repeated rate limiting, or when the harness itself
fails, and a later invocation continues from the records already written.
"""

import dataclasses
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from delegation_eval.arms import Arm
from delegation_eval.cases import EvalCase, RunLimits
from delegation_eval.claude_code import ClaudeCodeHarness, RunRequest
from delegation_eval.config_snapshot import ConfigSnapshot
from delegation_eval.headless_process import ProcessOutcome, run_headless
from delegation_eval.judging import SessionJudge, Verdict
from delegation_eval.run_records import RunKey, RunOutcome, RunRecord, RunStore
from delegation_eval.statistics import final_records
from delegation_eval.transcript import RunMetrics, parse_transcript_file
from delegation_eval.workspace import (
    RunWorkspace,
    create_run_workspace,
    read_tree_changes,
    read_tree_status,
    remove_run_workspace,
)

RATE_LIMIT_STREAK_LIMIT: int = 3


class EvaluatedSkillChanged(Exception):
    """The batch already holds runs of another content of the evaluated skill; one arm would mix two skills."""


class StopReason(StrEnum):
    FINISHED = "finished"
    RUN_BUDGET_SPENT = "run_budget_spent"
    COST_BUDGET_SPENT = "cost_budget_spent"
    RATE_LIMITED = "rate_limited"
    HARNESS_ERROR = "harness_error"


@dataclass(frozen=True)
class SuiteBudget:
    max_runs: int
    max_cost_usd: float
    # A case's dollar and time limits were set from runs on one model; a batch on a dearer or slower model
    # multiplies them by these.
    run_cost_limit_scale: float = 1.0
    run_time_limit_scale: float = 1.0

    def run_limits(self, case_limits: RunLimits) -> RunLimits:
        """The limits one run of this batch gets: the case's own, with dollars and seconds at this batch's model."""
        return dataclasses.replace(
            case_limits,
            max_cost_usd=case_limits.max_cost_usd * self.run_cost_limit_scale,
            timeout_seconds=round(case_limits.timeout_seconds * self.run_time_limit_scale),
        )


@dataclass(frozen=True)
class SuitePlan:
    cases: tuple[EvalCase, ...]
    arms: tuple[Arm, ...]
    repeats: int
    budget: SuiteBudget

    def run_keys(self) -> Iterator[tuple[EvalCase, RunKey]]:
        """Arms of one case run back to back, so the paired runs share conditions as closely as they can."""
        for repeat in range(1, self.repeats + 1):
            for case in self.cases:
                for arm in self.arms:
                    yield case, RunKey(case=case.name, arm=arm, repeat=repeat)


@dataclass(frozen=True)
class SuiteRunner:
    harness: ClaudeCodeHarness
    store: RunStore
    snapshot: ConfigSnapshot
    skill_package_dir: Path

    def run(self, plan: SuitePlan) -> StopReason:
        records: list[RunRecord] = self.store.load_records()
        for case, key in plan.run_keys():
            if _is_finished(key, records):
                continue
            stop_reason: StopReason | None = _budget_stop(records, plan.budget)
            if stop_reason is not None:
                return stop_reason
            record: RunRecord = self._run_one(
                case, key, plan.budget.run_limits(case.limits), _evaluated_skill_ids(records)
            )
            self.store.append(record)
            records.append(record)
            if record.outcome is RunOutcome.HARNESS_ERROR:
                return StopReason.HARNESS_ERROR
        return StopReason.FINISHED

    def _run_one(
        self, case: EvalCase, key: RunKey, limits: RunLimits, skill_ids_in_batch: frozenset[str]
    ) -> RunRecord:
        run_id: str = key.run_id
        workspace: RunWorkspace = create_run_workspace(
            root=self.store.work_root / run_id,
            files_dir=case.files_dir,
            fixture_skills=case.fixture_skills,
            snapshot=self.snapshot,
            skill_package_dir=self.skill_package_dir if key.arm.includes_skill else None,
            prior_conversation=case.prior_conversation,
        )
        try:
            _refuse_another_skill_content(workspace.evaluated_skill_id, skill_ids_in_batch)
            resume_session_id: str | None = (
                None if case.prior_conversation is None
                else self.harness.install_prior_conversation(case.prior_conversation, workspace)
            )
            request: RunRequest = RunRequest(
                prompt=case.prompt, limits=limits, allowed_tools=case.allowed_tools, arm=key.arm,
                resume_session_id=resume_session_id,
            )
            process: ProcessOutcome = run_headless(
                command=self.harness.command(request),
                environment=self.harness.environment(workspace, case.environment),
                working_dir=workspace.tree_dir,
                transcript_file=self.store.transcript_file(run_id),
                stderr_file=self.store.stderr_file(run_id),
                timeout_seconds=limits.timeout_seconds,
            )
            metrics: RunMetrics = parse_transcript_file(self.store.transcript_file(run_id), timed_out=process.timed_out)
            self.store.write_metrics(run_id, metrics)
            self.store.tree_status_file(run_id).write_text(read_tree_status(workspace.tree_dir), encoding="utf-8")
            judge: SessionJudge = SessionJudge(files=self.store, evaluated_skill_name=self.skill_package_dir.name)
            verdict: Verdict = judge.judge(case, key, metrics, workspace.tree_dir)
            self.store.tree_changes_file(run_id).write_text(read_tree_changes(workspace), encoding="utf-8")
            return judge.record(
                case, key, verdict, metrics, process.duration_seconds,
                evaluated_skill_id=workspace.evaluated_skill_id, regraded=False,
            )
        finally:
            remove_run_workspace(workspace)


def _evaluated_skill_ids(records: Sequence[RunRecord]) -> frozenset[str]:
    """The contents of the evaluated skill that the batch's reported runs had installed."""
    return frozenset(
        record.evaluated_skill_id for record in final_records(records) if record.evaluated_skill_id is not None
    )


def _refuse_another_skill_content(installed: str | None, in_batch: frozenset[str]) -> None:
    """Runs of one arm are compared as one skill, so a batch holds one content of the evaluated skill."""
    others: frozenset[str] = in_batch - {installed}
    if installed is not None and others:
        raise EvaluatedSkillChanged(
            f"this run would install evaluated skill content {installed}, but the batch holds runs of "
            f"{', '.join(sorted(others))}. Set those runs aside with set_aside_runs.py, or measure the changed "
            "skill in a batch of its own."
        )


def _is_finished(key: RunKey, records: Sequence[RunRecord]) -> bool:
    return any(record.key == key and record.outcome.is_final for record in records)


def _budget_stop(records: Sequence[RunRecord], budget: SuiteBudget) -> StopReason | None:
    """Only sessions spend the budget; a regrade re-judges a session already counted."""
    sessions: list[RunRecord] = [record for record in records if not record.regraded]
    if len(sessions) >= budget.max_runs:
        return StopReason.RUN_BUDGET_SPENT
    if sum(record.cost_usd or 0.0 for record in sessions) >= budget.max_cost_usd:
        return StopReason.COST_BUDGET_SPENT
    latest: Sequence[RunRecord] = sessions[-RATE_LIMIT_STREAK_LIMIT:]
    if len(latest) == RATE_LIMIT_STREAK_LIMIT and all(record.outcome is RunOutcome.RATE_LIMITED for record in latest):
        return StopReason.RATE_LIMITED
    return None

