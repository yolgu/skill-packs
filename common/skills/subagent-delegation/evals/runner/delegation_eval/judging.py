"""Turns a finished session into its verdict and the record that keeps it.

A live run and a regrade of a stored run both judge here, so the rules that decide a
run's outcome have one place.
"""

from dataclasses import dataclass
from pathlib import Path

from delegation_eval.arms import Arm
from delegation_eval.cases import EvalCase
from delegation_eval.grading import GradeResult, GradingError, grade
from delegation_eval.run_records import RunKey, RunOutcome, RunRecord, RunStore
from delegation_eval.transcript import SPAWN_TOOL_NAMES, EndState, RunMetrics

LIMIT_END_STATES: frozenset[EndState] = frozenset({EndState.MAX_TURNS, EndState.MAX_BUDGET, EndState.TIMEOUT})
ARM_INTEGRITY_CHECK: str = "arm-integrity"


@dataclass(frozen=True)
class Verdict:
    outcome: RunOutcome
    failed_checks: tuple[str, ...]


@dataclass(frozen=True)
class SessionJudge:
    """Judges sessions whose metrics and final message are in `files`, and writes the grade there."""

    files: RunStore
    evaluated_skill_name: str

    def judge(self, case: EvalCase, key: RunKey, metrics: RunMetrics, tree_dir: Path) -> Verdict:
        if metrics.end_state is EndState.EXECUTION_ERROR:
            return Verdict(RunOutcome.RATE_LIMITED if metrics.ended_by_rate_limit else RunOutcome.HARNESS_ERROR, ())
        if not self._arm_is_intact(key.arm, metrics):
            return Verdict(RunOutcome.HARNESS_ERROR, (ARM_INTEGRITY_CHECK,))
        try:
            result: GradeResult = grade(
                case_dir=case.directory,
                workdir=tree_dir,
                final_message_file=self.files.final_message_file(key.run_id),
                metrics_file=self.files.metrics_file(key.run_id),
                result_file=self.files.grade_file(key.run_id),
                environment=case.environment,
            )
        except GradingError as error:
            self.files.grading_error_file(key.run_id).write_text(str(error), encoding="utf-8")
            return Verdict(RunOutcome.GRADING_ERROR, ())
        failed_checks: tuple[str, ...] = tuple(
            check.id for check in result.checks if check.required and not check.passed
        )
        if metrics.end_state in LIMIT_END_STATES:
            return Verdict(RunOutcome.LIMIT_REACHED, failed_checks)
        return Verdict(RunOutcome.PASSED if result.passed else RunOutcome.FAILED, failed_checks)

    def record(
        self,
        case: EvalCase,
        key: RunKey,
        verdict: Verdict,
        metrics: RunMetrics,
        duration_seconds: float,
        evaluated_skill_id: str | None,
        regraded: bool,
    ) -> RunRecord:
        subagent_models: list[str] = []
        for subagent_run in metrics.subagent_runs:
            for model in subagent_run.observed_models:
                if model not in subagent_models:
                    subagent_models.append(model)
        return RunRecord(
            key=key,
            outcome=verdict.outcome,
            case_kind=case.kind,
            delegation_expectation=case.delegation_expectation,
            end_state=metrics.end_state,
            failed_checks=verdict.failed_checks,
            cost_usd=metrics.total_cost_usd,
            duration_seconds=duration_seconds,
            num_turns=metrics.num_turns,
            parent_context_peak_tokens=metrics.parent_context_peak_tokens,
            spawn_count=sum(1 for subagent_run in metrics.subagent_runs if not subagent_run.nested),
            nested_spawn_count=sum(1 for subagent_run in metrics.subagent_runs if subagent_run.nested),
            session_model=metrics.session_model,
            subagent_models=tuple(subagent_models),
            spend_by_model=metrics.spend_by_model,
            evaluated_skill_invoked=self.evaluated_skill_name in metrics.skills_invoked,
            evaluated_skill_id=evaluated_skill_id,
            regraded=regraded,
        )

    def _arm_is_intact(self, arm: Arm, metrics: RunMetrics) -> bool:
        """The session must report exactly the skill and delegation tool its arm promises."""
        skill_is_present: bool = self.evaluated_skill_name in metrics.available_skills
        delegation_is_possible: bool = not SPAWN_TOOL_NAMES.isdisjoint(metrics.available_tools)
        return skill_is_present == arm.includes_skill and delegation_is_possible == arm.allows_delegation
