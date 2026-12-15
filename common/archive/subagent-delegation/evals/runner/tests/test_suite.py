import dataclasses
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from delegation_eval.arms import Arm
from delegation_eval.cases import CaseEnvironment, DelegationExpectation, EvalCase, RunLimits
from delegation_eval.config_snapshot import ConfigSnapshot, take_config_snapshot
from delegation_eval.run_records import RunOutcome, RunRecord, RunStore, SuiteIdentity, SuiteIdentityMismatch
from delegation_eval.suite import EvaluatedSkillChanged, StopReason, SuiteBudget, SuitePlan, SuiteRunner
from delegation_eval.cost_split import UnsplitCause
from delegation_eval.statistics import subagent_cost_usd
from delegation_eval.transcript import EndState
from tests.support import (
    EVALUATED_SKILL_NAME,
    make_case,
    make_config_source,
    make_harness,
    make_prior_conversation,
    make_skill_package,
)

GENEROUS: SuiteBudget = SuiteBudget(max_runs=100, max_cost_usd=100.0)
GRADER_THAT_NEEDS_THE_CASE_TOOL: str = '''
import json
import os
import sys
from pathlib import Path

workdir: Path = Path(sys.argv[sys.argv.index("--workdir") + 1])
out: Path = Path(sys.argv[sys.argv.index("--out") + 1])
session_had_tool: bool = (workdir / "answer.txt").read_text(encoding="utf-8").strip() == "fixed"
grader_has_tool: bool = os.environ.get("CASE_TOOL_HOME") == "/opt/case"
checks: list[dict[str, object]] = [
    {"id": "session-had-the-tool", "passed": session_had_tool, "required": True, "detail": ""},
    {"id": "grader-has-the-tool", "passed": grader_has_tool, "required": True, "detail": ""},
]
out.write_text(json.dumps({"passed": session_had_tool and grader_has_tool, "checks": checks}), encoding="utf-8")
'''


class SuiteRunTest(unittest.TestCase):
    def setUp(self) -> None:
        self._scratch: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
        self.addCleanup(self._scratch.cleanup)
        self.root: Path = Path(self._scratch.name).resolve()
        self.store: RunStore = RunStore(self.root / "runs" / "suite")
        self.skill_package_dir: Path = make_skill_package(self.root)
        snapshot: ConfigSnapshot = take_config_snapshot(
            make_config_source(self.root), self.root / "snapshots", EVALUATED_SKILL_NAME
        )
        self.runner: SuiteRunner = self.runner_with(snapshot)

    def runner_with(self, snapshot: ConfigSnapshot) -> SuiteRunner:
        return SuiteRunner(
            harness=make_harness(self.root), store=self.store, snapshot=snapshot, skill_package_dir=self.skill_package_dir
        )

    def case(self, name: str, scenario: str, **options: object) -> EvalCase:
        return make_case(self.root / "cases", name, scenario, **options)  # type: ignore[arg-type]

    def plan(self, cases: list[EvalCase], arms: tuple[Arm, ...] = (Arm.NO_SKILL, Arm.NEW_SKILL), repeats: int = 1,
             budget: SuiteBudget = GENEROUS) -> SuitePlan:
        return SuitePlan(cases=tuple(cases), arms=arms, repeats=repeats, budget=budget)

    def outcomes(self) -> dict[str, RunOutcome]:
        return {record.key.run_id: record.outcome for record in self.store.load_records()}

    def test_each_run_is_graded_recorded_and_its_work_tree_removed(self) -> None:
        stop: StopReason = self.runner.run(self.plan([self.case("fixes", "fix"), self.case("idles", "noop")]))

        self.assertEqual(stop, StopReason.FINISHED)
        self.assertEqual(
            self.outcomes(),
            {
                "fixes__no_skill__r1": RunOutcome.PASSED, "fixes__new_skill__r1": RunOutcome.PASSED,
                "idles__no_skill__r1": RunOutcome.FAILED, "idles__new_skill__r1": RunOutcome.FAILED,
            },
        )
        failed: RunRecord = next(record for record in self.store.load_records() if record.key.case == "idles")
        self.assertEqual(failed.failed_checks, ("answer-is-fixed",))
        self.assertEqual(failed.cost_usd, 0.2)
        self.assertTrue(self.store.transcript_file("fixes__no_skill__r1").is_file())
        self.assertTrue(self.store.metrics_file("fixes__no_skill__r1").is_file())
        self.assertTrue(self.store.grade_file("fixes__no_skill__r1").is_file())
        self.assertIn("+fixed", self.store.tree_changes_file("fixes__no_skill__r1").read_text(encoding="utf-8"))
        self.assertIn("?? answer.txt", self.store.tree_status_file("fixes__no_skill__r1").read_text(encoding="utf-8"))
        self.assertEqual(list(self.store.work_root.iterdir()), [])

    def test_the_session_and_the_grading_script_both_get_the_tools_the_case_needs(self) -> None:
        equipped: EvalCase = dataclasses.replace(
            self.case("equipped", "use-case-tool"),
            environment=CaseEnvironment(path_entries=(), variables={"CASE_TOOL_HOME": "/opt/case"}),
        )
        bare: EvalCase = self.case("bare", "use-case-tool")
        for case in (equipped, bare):
            (case.directory / "graders" / "grade.py").write_text(GRADER_THAT_NEEDS_THE_CASE_TOOL, encoding="utf-8")

        self.runner.run(self.plan([equipped, bare], arms=(Arm.NO_SKILL,)))

        self.assertEqual(
            self.outcomes(), {"equipped__no_skill__r1": RunOutcome.PASSED, "bare__no_skill__r1": RunOutcome.FAILED}
        )
        bare_record: RunRecord = next(record for record in self.store.load_records() if record.key.case == "bare")
        self.assertEqual(bare_record.failed_checks, ("session-had-the-tool", "grader-has-the-tool"))

    def test_a_case_with_a_prior_conversation_resumes_it_and_keeps_only_the_runs_own_changes(self) -> None:
        plain_case: EvalCase = self.case("resumes", "recall")
        case: EvalCase = dataclasses.replace(plain_case, prior_conversation=make_prior_conversation(plain_case.directory))

        stop: StopReason = self.runner.run(self.plan([case], arms=(Arm.NEW_SKILL,)))

        self.assertEqual(stop, StopReason.FINISHED)
        self.assertEqual(self.outcomes(), {"resumes__new_skill__r1": RunOutcome.PASSED})
        self.assertEqual(self.store.final_message_file("resumes__new_skill__r1").read_text(encoding="utf-8"), "README를 고쳤습니다.")
        changes: str = self.store.tree_changes_file("resumes__new_skill__r1").read_text(encoding="utf-8")
        self.assertIn("+fixed", changes)
        self.assertNotIn("README.md", changes)

    def test_the_record_tells_who_spawned_what_on_which_model(self) -> None:
        self.runner.run(self.plan([self.case("delegates", "delegate", expectation=DelegationExpectation.WORTHWHILE)], arms=(Arm.NEW_SKILL,)))

        record: RunRecord = self.store.load_records()[0]
        self.assertEqual(record.outcome, RunOutcome.PASSED)
        self.assertEqual(record.spawn_count, 1)
        self.assertEqual(record.subagent_models, ("claude-haiku-5-5",))
        self.assertEqual(record.parent_context_peak_tokens, 4010)
        self.assertEqual({spend.model: spend.cost_usd for spend in record.spend_by_model}, {"claude-opus-5-5": 0.4, "claude-haiku-5-5": 0.1})
        self.assertEqual(record.delegation_expectation, DelegationExpectation.WORTHWHILE)

    def test_a_stored_record_splits_the_cost_of_a_subagent_that_ran_on_the_session_model(self) -> None:
        """The fake session's docstring works the split out by hand: $0.102040 of $0.219088 went to the subagent."""
        self.runner.run(self.plan([self.case("delegates", "delegate-on-session-model")], arms=(Arm.NEW_SKILL,)))

        record: RunRecord = self.store.load_records()[0]
        subagent_cost: float | UnsplitCause = subagent_cost_usd(record)
        assert not isinstance(subagent_cost, UnsplitCause)
        self.assertAlmostEqual(subagent_cost, 0.102040, places=12)
        self.assertAlmostEqual(record.cost_usd or 0.0, 0.219088, places=12)

    def test_running_again_continues_instead_of_repeating_finished_runs(self) -> None:
        plan: SuitePlan = self.plan([self.case("fixes", "fix")], repeats=2)
        self.runner.run(self.plan([self.case("fixes-first", "fix")]))
        self.runner.run(plan)
        records_after_first_pass: int = len(self.store.load_records())

        stop: StopReason = self.runner.run(plan)

        self.assertEqual(stop, StopReason.FINISHED)
        self.assertEqual(len(self.store.load_records()), records_after_first_pass)

    def test_a_batch_on_a_dearer_slower_model_raises_each_runs_dollar_and_time_limits(self) -> None:
        case_limits: RunLimits = RunLimits(max_turns=80, timeout_seconds=600, max_cost_usd=5.0)
        dearer_and_slower: SuiteBudget = SuiteBudget(
            max_runs=40, max_cost_usd=140.0, run_cost_limit_scale=2.0, run_time_limit_scale=1.5
        )

        self.assertEqual(
            dearer_and_slower.run_limits(case_limits), RunLimits(max_turns=80, timeout_seconds=900, max_cost_usd=10.0)
        )
        self.assertEqual(GENEROUS.run_limits(case_limits), case_limits)

    def test_a_run_whose_earlier_attempt_was_interrupted_starts_from_a_fresh_folder(self) -> None:
        leftover: Path = self.store.work_root / "fixes__no_skill__r1" / "tree"
        leftover.mkdir(parents=True)
        (leftover / "answer.txt").write_text("half done", encoding="utf-8")

        stop: StopReason = self.runner.run(self.plan([self.case("fixes", "fix")], arms=(Arm.NO_SKILL,)))

        self.assertEqual(stop, StopReason.FINISHED)
        self.assertEqual(self.outcomes(), {"fixes__no_skill__r1": RunOutcome.PASSED})

    def test_runs_with_the_skill_record_which_content_of_it_they_had(self) -> None:
        self.runner.run(self.plan([self.case("fixes", "fix")]))

        skill_ids: dict[Arm, str | None] = {record.key.arm: record.evaluated_skill_id for record in self.store.load_records()}
        self.assertIsNone(skill_ids[Arm.NO_SKILL])
        self.assertIsNotNone(skill_ids[Arm.NEW_SKILL])

    def test_a_batch_refuses_a_run_once_the_evaluated_skill_has_changed(self) -> None:
        first_case: EvalCase = self.case("fixes", "fix")
        self.runner.run(self.plan([first_case]))
        (self.skill_package_dir / "SKILL.md").write_text("# Skill under evaluation, revised\n", encoding="utf-8")
        more_cases: SuitePlan = self.plan([first_case, self.case("fixes-too", "fix")])

        with self.assertRaises(EvaluatedSkillChanged):
            self.runner.run(more_cases)

        self.assertEqual(
            self.outcomes(),
            {"fixes__no_skill__r1": RunOutcome.PASSED, "fixes__new_skill__r1": RunOutcome.PASSED,
             "fixes-too__no_skill__r1": RunOutcome.PASSED},
        )
        self.assertEqual(list(self.store.work_root.iterdir()), [])

    def test_a_changed_skill_does_not_stop_runs_that_leave_the_skill_out(self) -> None:
        self.runner.run(self.plan([self.case("fixes", "fix")]))
        (self.skill_package_dir / "SKILL.md").write_text("# Skill under evaluation, revised\n", encoding="utf-8")

        stop: StopReason = self.runner.run(self.plan([self.case("fixes-too", "fix")], arms=(Arm.NO_SKILL,)))

        self.assertEqual(stop, StopReason.FINISHED)

    def test_a_run_stored_before_skill_content_was_recorded_does_not_block_the_batch(self) -> None:
        first_case: EvalCase = self.case("fixes", "fix")
        self.runner.run(self.plan([first_case]))
        records_file: Path = self.store.directory / "records.jsonl"
        records_file.write_text(
            "".join(
                json.dumps({key: value for key, value in record.to_json().items() if key != "evaluated_skill_id"}) + "\n"
                for record in self.store.load_records()
            ),
            encoding="utf-8",
        )

        stop: StopReason = self.runner.run(self.plan([first_case, self.case("fixes-too", "fix")]))

        self.assertEqual(stop, StopReason.FINISHED)

    def test_the_batch_stops_at_its_run_budget_and_at_its_cost_budget(self) -> None:
        cases: list[EvalCase] = [self.case("a", "fix"), self.case("b", "fix")]

        by_runs: StopReason = self.runner.run(self.plan(cases, budget=SuiteBudget(max_runs=3, max_cost_usd=100.0)))
        self.assertEqual(by_runs, StopReason.RUN_BUDGET_SPENT)
        self.assertEqual(len(self.store.load_records()), 3)

        shutil.rmtree(self.root / "runs")
        by_cost: StopReason = self.runner.run(self.plan(cases, budget=SuiteBudget(max_runs=100, max_cost_usd=1.0)))
        self.assertEqual(by_cost, StopReason.COST_BUDGET_SPENT)
        self.assertEqual(len(self.store.load_records()), 2)

    def test_three_rate_limited_runs_in_a_row_stop_the_batch_and_are_retried_later(self) -> None:
        cases: list[EvalCase] = [self.case(f"limited-{index}", "rate-limit") for index in range(3)]

        stop: StopReason = self.runner.run(self.plan(cases))

        self.assertEqual(stop, StopReason.RATE_LIMITED)
        self.assertEqual(list(self.outcomes().values()), [RunOutcome.RATE_LIMITED] * 3)

    def test_a_harness_failure_stops_the_batch_at_once(self) -> None:
        stop: StopReason = self.runner.run(self.plan([self.case("crashes", "crash"), self.case("fixes", "fix")]))

        self.assertEqual(stop, StopReason.HARNESS_ERROR)
        self.assertEqual(self.outcomes(), {"crashes__no_skill__r1": RunOutcome.HARNESS_ERROR})

    def test_a_run_past_its_time_limit_counts_as_limit_reached_not_as_a_failure(self) -> None:
        self.runner.run(self.plan([self.case("hangs", "hang", timeout_seconds=1)], arms=(Arm.NO_SKILL,)))

        record: RunRecord = self.store.load_records()[0]
        self.assertEqual(record.outcome, RunOutcome.LIMIT_REACHED)
        self.assertEqual(record.end_state, EndState.TIMEOUT)
        self.assertEqual(record.failed_checks, ("answer-is-fixed",))

    def test_the_single_agent_arm_runs_without_the_delegation_tool(self) -> None:
        self.runner.run(self.plan([self.case("fixes", "fix")], arms=(Arm.NO_DELEGATION,)))

        self.assertEqual(self.outcomes(), {"fixes__no_delegation__r1": RunOutcome.PASSED})
        opening_message: str = self.store.transcript_file("fixes__no_delegation__r1").read_text(encoding="utf-8").splitlines()[0]
        self.assertNotIn('"Task"', opening_message)

    def test_an_arm_that_allows_delegation_sees_the_tool_under_the_name_the_session_lists(self) -> None:
        self.runner.run(self.plan([self.case("fixes", "fix")], arms=(Arm.NO_SKILL,)))

        opening_message: str = self.store.transcript_file("fixes__no_skill__r1").read_text(encoding="utf-8").splitlines()[0]
        self.assertIn('"Task"', opening_message)
        self.assertEqual(self.outcomes(), {"fixes__no_skill__r1": RunOutcome.PASSED})

    def test_a_session_whose_skills_do_not_match_its_arm_is_a_harness_error(self) -> None:
        leaky_config: Path = make_config_source(self.root / "leaky")
        (leaky_config / "skills" / EVALUATED_SKILL_NAME).mkdir()
        (leaky_config / "skills" / EVALUATED_SKILL_NAME / "SKILL.md").write_text("# Left installed\n", encoding="utf-8")
        leaky_snapshot: ConfigSnapshot = take_config_snapshot(leaky_config, self.root / "snapshots", "another-skill")

        stop: StopReason = self.runner_with(leaky_snapshot).run(self.plan([self.case("fixes", "fix")], arms=(Arm.NO_SKILL,)))

        self.assertEqual(stop, StopReason.HARNESS_ERROR)
        self.assertEqual(self.store.load_records()[0].failed_checks, ("arm-integrity",))

    def test_a_broken_grading_script_is_recorded_as_such_and_the_run_is_repeated_next_time(self) -> None:
        case: EvalCase = self.case("broken-grader", "fix")
        (case.directory / "graders" / "grade.py").write_text("raise SystemExit(4)\n", encoding="utf-8")

        self.runner.run(self.plan([case], arms=(Arm.NO_SKILL,)))
        self.runner.run(self.plan([case], arms=(Arm.NO_SKILL,)))

        self.assertEqual([record.outcome for record in self.store.load_records()], [RunOutcome.GRADING_ERROR] * 2)
        self.assertIn("exited with 4", self.store.grading_error_file("broken-grader__no_skill__r1").read_text(encoding="utf-8"))


class SuiteIdentityTest(unittest.TestCase):
    def test_a_batch_cannot_be_continued_under_a_different_identity(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            store: RunStore = RunStore(Path(scratch) / "suite")
            identity: SuiteIdentity = SuiteIdentity(
                harness="claude-code", harness_version="2.1.335", model="claude-opus-5-5", effort="xhigh",
                config_snapshot_id="abc123abc123", price_basis="claude-code-list-price", permission_mode="dontAsk",
                reads_user_configuration=True,
            )
            store.bind_identity(identity)
            store.bind_identity(identity)

            self.assertEqual(store.read_identity(), identity)
            with self.assertRaises(SuiteIdentityMismatch):
                store.bind_identity(SuiteIdentity(**{**identity.__dict__, "model": "claude-fable-5-2"}))


if __name__ == "__main__":
    unittest.main()
