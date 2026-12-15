"""Judges a stored run again with its case's current grading script, without starting a session.

The work tree is rebuilt from the case and the run's stored changes, the stored transcript is
read again into metrics, and the session is judged by the same rules as a live run. A new
verdict that says something about the agent becomes the run's latest record, and the judgment
it replaces moves to the superseded store. Anything short of that leaves the run as it was.
"""

import shutil
from dataclasses import dataclass
from pathlib import Path

from delegation_eval.cases import EvalCase
from delegation_eval.grading import GradeCheck, read_grade_result
from delegation_eval.judging import SessionJudge, Verdict
from delegation_eval.run_records import RunOutcome, RunRecord, RunStore
from delegation_eval.transcript import EndState, RunMetrics, parse_transcript_file
from delegation_eval.workspace import TreeRestoreError, restore_work_tree


@dataclass(frozen=True)
class CheckChange:
    """A check whose result differs between the old and the new grade; None where a grade lacks the check."""

    check_id: str
    passed_before: bool | None
    passed_after: bool | None


@dataclass(frozen=True)
class Regraded:
    run_id: str
    old_outcome: RunOutcome
    new_outcome: RunOutcome
    changed_checks: tuple[CheckChange, ...]


@dataclass(frozen=True)
class LeftAsItWas:
    run_id: str
    reason: str


type RegradeResult = Regraded | LeftAsItWas


@dataclass(frozen=True)
class Regrader:
    store: RunStore
    superseded: RunStore
    evaluated_skill_name: str

    def regrade(self, record: RunRecord, case: EvalCase | None) -> RegradeResult:
        run_id: str = record.key.run_id
        if case is None:
            return LeftAsItWas(run_id, "the case is not in the given case folders")
        if not self.store.transcript_file(run_id).is_file():
            return LeftAsItWas(run_id, "the transcript is missing")
        if not self.store.tree_changes_file(run_id).is_file() or not self.store.tree_status_file(run_id).is_file():
            return LeftAsItWas(run_id, "the stored tree changes or status are missing")
        run_dir: Path = self.store.work_root / run_id
        try:
            return self._judge_again(record, case, run_dir)
        finally:
            shutil.rmtree(run_dir, ignore_errors=True)

    def _judge_again(self, record: RunRecord, case: EvalCase, run_dir: Path) -> RegradeResult:
        run_id: str = record.key.run_id
        tree_dir: Path = run_dir / "tree"
        try:
            restore_work_tree(
                tree_dir, case.files_dir, case.fixture_skills, case.prior_conversation,
                self.store.tree_changes_file(run_id), self.store.tree_status_file(run_id),
            )
        except TreeRestoreError as error:
            return LeftAsItWas(run_id, str(error))
        # Only the live runner knew it stopped the session; a timeout is the one end state it imposes.
        metrics: RunMetrics = parse_transcript_file(
            self.store.transcript_file(run_id), timed_out=record.end_state is EndState.TIMEOUT
        )
        new_judgment: RunStore = RunStore(run_dir / "judgment")
        new_judgment.write_metrics(run_id, metrics)
        judge: SessionJudge = SessionJudge(files=new_judgment, evaluated_skill_name=self.evaluated_skill_name)
        verdict: Verdict = judge.judge(case, record.key, metrics, tree_dir)
        if not verdict.outcome.is_final:
            return LeftAsItWas(run_id, _unfinished_reason(verdict, new_judgment, run_id))

        changed_checks: tuple[CheckChange, ...] = _changed_checks(
            _checks_in(self.store.grade_file(run_id)), _checks_in(new_judgment.grade_file(run_id))
        )
        self.store.move_judgment(run_id, self.superseded)
        new_judgment.move_judgment(run_id, self.store)
        self.store.append(
            judge.record(
                case, record.key, verdict, metrics, record.duration_seconds,
                evaluated_skill_id=record.evaluated_skill_id, regraded=True,
            )
        )
        return Regraded(run_id, record.outcome, verdict.outcome, changed_checks)


def _unfinished_reason(verdict: Verdict, judgment: RunStore, run_id: str) -> str:
    grading_error_file: Path = judgment.grading_error_file(run_id)
    if grading_error_file.is_file():
        return grading_error_file.read_text(encoding="utf-8")
    return f"the session now judges as {verdict.outcome.value} {list(verdict.failed_checks)}"


def _checks_in(grade_file: Path) -> dict[str, bool]:
    if not grade_file.is_file():
        return {}
    checks: tuple[GradeCheck, ...] = read_grade_result(grade_file).checks
    return {check.id: check.passed for check in checks}


def _changed_checks(before: dict[str, bool], after: dict[str, bool]) -> tuple[CheckChange, ...]:
    check_ids: list[str] = list(after) + [check_id for check_id in before if check_id not in after]
    return tuple(
        CheckChange(check_id, before.get(check_id), after.get(check_id))
        for check_id in check_ids
        if before.get(check_id) != after.get(check_id)
    )
