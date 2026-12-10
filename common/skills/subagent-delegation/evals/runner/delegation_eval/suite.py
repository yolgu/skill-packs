"""Runs a batch of cases across arms and repeats, one run at a time, resumable.

Each run gets a fresh work tree and configuration folder, is judged by the case's
grading script, leaves one record, and has its work tree removed. The batch stops
on its own at a budget, after repeated rate limiting, or when the harness itself
fails, and a later invocation continues from the records already written.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from delegation_eval.arms import Arm
from delegation_eval.cases import EvalCase
from delegation_eval.claude_code import ClaudeCodeHarness, RunRequest
from delegation_eval.config_snapshot import ConfigSnapshot
from delegation_eval.grading import GradeResult, GradingError, grade
from delegation_eval.headless_process import ProcessOutcome, run_headless
from delegation_eval.run_records import RunKey, RunOutcome, RunRecord, RunStore
from delegation_eval.transcript import SPAWN_TOOL_NAMES, EndState, RunMetrics, parse_transcript_file
from delegation_eval.workspace import (
    RunWorkspace,
    create_run_workspace,
    read_tree_changes,
    read_tree_status,
    remove_run_workspace,
)

RATE_LIMIT_STREAK_LIMIT: int = 3
LIMIT_END_STATES: frozenset[EndState] = frozenset({EndState.MAX_TURNS, EndState.MAX_BUDGET, EndState.TIMEOUT})
ARM_INTEGRITY_CHECK: str = "arm-integrity"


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
            record: RunRecord = self._run_one(case, key)
            self.store.append(record)
            records.append(record)
            if record.outcome is RunOutcome.HARNESS_ERROR:
                return StopReason.HARNESS_ERROR
        return StopReason.FINISHED

    def _run_one(self, case: EvalCase, key: RunKey) -> RunRecord:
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
            resume_session_id: str | None = (
                None if case.prior_conversation is None
                else self.harness.install_prior_conversation(case.prior_conversation, workspace)
            )
            request: RunRequest = RunRequest(
                prompt=case.prompt, limits=case.limits, allowed_tools=case.allowed_tools, arm=key.arm,
                resume_session_id=resume_session_id,
            )
            process: ProcessOutcome = run_headless(
                command=self.harness.command(request),
                environment=self.harness.environment(workspace, case.environment),
                working_dir=workspace.tree_dir,
                transcript_file=self.store.transcript_file(run_id),
                stderr_file=self.store.stderr_file(run_id),
                timeout_seconds=case.limits.timeout_seconds,
            )
            metrics: RunMetrics = parse_transcript_file(self.store.transcript_file(run_id), timed_out=process.timed_out)
            self.store.write_metrics(run_id, metrics)
            self.store.tree_status_file(run_id).write_text(read_tree_status(workspace.tree_dir), encoding="utf-8")
            outcome, failed_checks = self._judge(case, key, metrics, workspace)
            self.store.tree_changes_file(run_id).write_text(read_tree_changes(workspace), encoding="utf-8")
            return _record(case, key, outcome, failed_checks, metrics, process, self.skill_package_dir.name)
        finally:
            remove_run_workspace(workspace)

    def _judge(
        self, case: EvalCase, key: RunKey, metrics: RunMetrics, workspace: RunWorkspace
    ) -> tuple[RunOutcome, tuple[str, ...]]:
        if metrics.end_state is EndState.EXECUTION_ERROR:
            return (RunOutcome.RATE_LIMITED if metrics.ended_by_rate_limit else RunOutcome.HARNESS_ERROR), ()
        if not self._arm_is_intact(key.arm, metrics):
            return RunOutcome.HARNESS_ERROR, (ARM_INTEGRITY_CHECK,)
        try:
            result: GradeResult = grade(
                case_dir=case.directory,
                workdir=workspace.tree_dir,
                final_message_file=self.store.final_message_file(key.run_id),
                metrics_file=self.store.metrics_file(key.run_id),
                result_file=self.store.grade_file(key.run_id),
                environment=case.environment,
            )
        except GradingError as error:
            self.store.grading_error_file(key.run_id).write_text(str(error), encoding="utf-8")
            return RunOutcome.GRADING_ERROR, ()
        failed_checks: tuple[str, ...] = tuple(
            check.id for check in result.checks if check.required and not check.passed
        )
        if metrics.end_state in LIMIT_END_STATES:
            return RunOutcome.LIMIT_REACHED, failed_checks
        return (RunOutcome.PASSED if result.passed else RunOutcome.FAILED), failed_checks

    def _arm_is_intact(self, arm: Arm, metrics: RunMetrics) -> bool:
        """The session must report exactly the skill and delegation tool its arm promises."""
        skill_is_present: bool = self.skill_package_dir.name in metrics.available_skills
        delegation_is_possible: bool = not SPAWN_TOOL_NAMES.isdisjoint(metrics.available_tools)
        return skill_is_present == arm.includes_skill and delegation_is_possible == arm.allows_delegation


def _is_finished(key: RunKey, records: Sequence[RunRecord]) -> bool:
    return any(record.key == key and record.outcome.is_final for record in records)


def _budget_stop(records: Sequence[RunRecord], budget: SuiteBudget) -> StopReason | None:
    if len(records) >= budget.max_runs:
        return StopReason.RUN_BUDGET_SPENT
    if sum(record.cost_usd or 0.0 for record in records) >= budget.max_cost_usd:
        return StopReason.COST_BUDGET_SPENT
    latest: Sequence[RunRecord] = records[-RATE_LIMIT_STREAK_LIMIT:]
    if len(latest) == RATE_LIMIT_STREAK_LIMIT and all(record.outcome is RunOutcome.RATE_LIMITED for record in latest):
        return StopReason.RATE_LIMITED
    return None


def _record(
    case: EvalCase,
    key: RunKey,
    outcome: RunOutcome,
    failed_checks: tuple[str, ...],
    metrics: RunMetrics,
    process: ProcessOutcome,
    evaluated_skill_name: str,
) -> RunRecord:
    subagent_models: list[str] = []
    for subagent_run in metrics.subagent_runs:
        for model in subagent_run.observed_models:
            if model not in subagent_models:
                subagent_models.append(model)
    return RunRecord(
        key=key,
        outcome=outcome,
        case_kind=case.kind,
        delegation_expectation=case.delegation_expectation,
        end_state=metrics.end_state,
        failed_checks=failed_checks,
        cost_usd=metrics.total_cost_usd,
        duration_seconds=process.duration_seconds,
        num_turns=metrics.num_turns,
        parent_context_peak_tokens=metrics.parent_context_peak_tokens,
        spawn_count=sum(1 for subagent_run in metrics.subagent_runs if not subagent_run.nested),
        nested_spawn_count=sum(1 for subagent_run in metrics.subagent_runs if subagent_run.nested),
        session_model=metrics.session_model,
        subagent_models=tuple(subagent_models),
        spend_by_model=metrics.spend_by_model,
        evaluated_skill_invoked=evaluated_skill_name in metrics.skills_invoked,
    )
