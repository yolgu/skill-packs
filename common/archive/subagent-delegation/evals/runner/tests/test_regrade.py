import contextlib
import importlib.util
import dataclasses
import io
import json
import tempfile
import unittest
from pathlib import Path

from delegation_eval.arms import Arm
from delegation_eval.cases import EvalCase
from delegation_eval.config_snapshot import ConfigSnapshot, take_config_snapshot
from delegation_eval.cost_split import UnsplitCause
from delegation_eval.regrade import CheckChange, LeftAsItWas, Regraded, RegradeResult, Regrader
from delegation_eval.run_records import RunOutcome, RunRecord, RunStore
from delegation_eval.statistics import final_records, subagent_cost_usd
from delegation_eval.suite import SuiteBudget, SuitePlan, SuiteRunner
from tests.support import (
    EVALUATED_SKILL_NAME,
    GRADER_SOURCE,
    make_case,
    make_config_source,
    make_harness,
    make_prior_conversation,
    make_skill_package,
)

YAML_IS_AVAILABLE: bool = importlib.util.find_spec("yaml") is not None
GENEROUS: SuiteBudget = SuiteBudget(max_runs=100, max_cost_usd=100.0)
# Passes any answer: the corrected grading script of a case whose first one was too strict.
LENIENT_GRADER: str = '''
import json
import sys
from pathlib import Path

out: Path = Path(sys.argv[sys.argv.index("--out") + 1])
checks: list[dict[str, object]] = [{"id": "answer-is-fixed", "passed": True, "required": True, "detail": "corrected"}]
out.write_text(json.dumps({"passed": True, "checks": checks}), encoding="utf-8")
'''
# Passes only when the tree holds what the prior conversation left and what the run itself wrote.
GRADER_OF_THE_RESUMED_TREE: str = '''
import json
import sys
from pathlib import Path

workdir: Path = Path(sys.argv[sys.argv.index("--workdir") + 1])
out: Path = Path(sys.argv[sys.argv.index("--out") + 1])
checks: list[dict[str, object]] = [
    {"id": "prior-readme", "passed": (workdir / "README.md").read_text(encoding="utf-8") == "A tiny project.\\n",
     "required": True, "detail": ""},
    {"id": "prior-plan", "passed": (workdir / "notes" / "plan.md").is_file(), "required": True, "detail": ""},
    {"id": "run-answer", "passed": (workdir / "answer.txt").read_text(encoding="utf-8") == "fixed\\n",
     "required": True, "detail": ""},
]
passed: bool = all(check["passed"] for check in checks)
out.write_text(json.dumps({"passed": passed, "checks": checks}), encoding="utf-8")
'''
BROKEN_GRADER: str = "raise SystemExit(4)\n"


class RegradeTest(unittest.TestCase):
    def setUp(self) -> None:
        self._scratch: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
        self.addCleanup(self._scratch.cleanup)
        self.root: Path = Path(self._scratch.name).resolve()
        self.store: RunStore = RunStore(self.root / "runs" / "suite")
        self.superseded: RunStore = self.store.superseded("first-regrade")
        snapshot: ConfigSnapshot = take_config_snapshot(
            make_config_source(self.root), self.root / "snapshots", EVALUATED_SKILL_NAME
        )
        self.runner: SuiteRunner = SuiteRunner(
            harness=make_harness(self.root), store=self.store, snapshot=snapshot,
            skill_package_dir=make_skill_package(self.root),
        )
        self.regrader: Regrader = Regrader(
            store=self.store, superseded=self.superseded, evaluated_skill_name=EVALUATED_SKILL_NAME
        )

    def run_live(self, case: EvalCase, arm: Arm = Arm.NO_SKILL) -> RunRecord:
        self.runner.run(SuitePlan(cases=(case,), arms=(arm,), repeats=1, budget=GENEROUS))
        return self.store.load_records()[-1]

    def regrade(self, record: RunRecord, case: EvalCase | None) -> RegradeResult:
        return self.regrader.regrade(record, case)

    def test_a_run_whose_grading_script_changed_gets_the_new_verdict_and_keeps_the_old_one(self) -> None:
        case: EvalCase = make_case(self.root / "cases", "idles", "noop")
        stored: RunRecord = self.run_live(case)
        run_id: str = stored.key.run_id
        old_grade: str = self.store.grade_file(run_id).read_text(encoding="utf-8")
        (case.directory / "graders" / "grade.py").write_text(LENIENT_GRADER, encoding="utf-8")

        result: RegradeResult = self.regrade(stored, case)

        self.assertEqual(
            result,
            Regraded(
                run_id=run_id, old_outcome=RunOutcome.FAILED, new_outcome=RunOutcome.PASSED,
                changed_checks=(CheckChange(check_id="answer-is-fixed", passed_before=False, passed_after=True),),
            ),
        )
        records: list[RunRecord] = self.store.load_records()
        self.assertEqual([record.outcome for record in records], [RunOutcome.FAILED, RunOutcome.PASSED])
        self.assertEqual([record.regraded for record in records], [False, True])
        self.assertEqual(final_records(records), [records[1]])
        self.assertEqual(records[1].cost_usd, stored.cost_usd)
        self.assertEqual(records[1].duration_seconds, stored.duration_seconds)
        self.assertIn('"detail": "corrected"', self.store.grade_file(run_id).read_text(encoding="utf-8"))
        self.assertEqual(self.superseded.grade_file(run_id).read_text(encoding="utf-8"), old_grade)
        self.assertTrue(self.superseded.metrics_file(run_id).is_file())
        self.assertTrue(self.store.metrics_file(run_id).is_file())
        self.assertEqual(list(self.store.work_root.iterdir()), [])

    def test_a_regraded_run_keeps_the_skill_content_the_session_had(self) -> None:
        case: EvalCase = make_case(self.root / "cases", "idles", "noop")
        stored: RunRecord = self.run_live(case, Arm.NEW_SKILL)
        (case.directory / "graders" / "grade.py").write_text(LENIENT_GRADER, encoding="utf-8")

        self.regrade(stored, case)

        self.assertIsNotNone(stored.evaluated_skill_id)
        self.assertEqual(self.store.load_records()[-1].evaluated_skill_id, stored.evaluated_skill_id)

    def test_a_run_after_a_prior_conversation_is_rebuilt_with_both_the_conversation_and_the_run_changes(self) -> None:
        plain_case: EvalCase = make_case(self.root / "cases", "resumes", "recall")
        case: EvalCase = dataclasses.replace(plain_case, prior_conversation=make_prior_conversation(plain_case.directory))
        stored: RunRecord = self.run_live(case, Arm.NEW_SKILL)
        (case.directory / "graders" / "grade.py").write_text(GRADER_OF_THE_RESUMED_TREE, encoding="utf-8")

        result: RegradeResult = self.regrade(stored, case)

        assert isinstance(result, Regraded), result
        self.assertEqual(result.new_outcome, RunOutcome.PASSED)
        self.assertEqual(self.store.load_records()[-1].failed_checks, ())

    def test_a_record_stored_before_token_counts_gains_them_and_its_cost_can_be_split(self) -> None:
        case: EvalCase = make_case(self.root / "cases", "delegates", "delegate-on-session-model")
        stored: RunRecord = self.run_live(case, Arm.NEW_SKILL)
        self.rewrite_without_token_counts()
        old_format: RunRecord = self.store.load_records()[0]
        self.assertIs(subagent_cost_usd(old_format), UnsplitCause.TOKENS_NOT_RECORDED)

        result: RegradeResult = self.regrade(old_format, case)

        assert isinstance(result, Regraded), result
        regraded: RunRecord = self.store.load_records()[-1]
        subagent_cost: float | UnsplitCause = subagent_cost_usd(regraded)
        assert not isinstance(subagent_cost, UnsplitCause)
        self.assertAlmostEqual(subagent_cost, 0.102040, places=12)
        self.assertEqual(regraded.cost_usd, stored.cost_usd)

    def rewrite_without_token_counts(self) -> None:
        """Give `records.jsonl` the shape it had before token counts were kept and before regrades existed."""
        records_file: Path = self.root / "runs" / "suite" / "records.jsonl"
        payload: dict[str, object] = json.loads(records_file.read_text(encoding="utf-8").splitlines()[0])
        del payload["regraded"]
        payload["spend_by_model"] = [
            {"model": spend["model"], "input_tokens": 1, "output_tokens": 1, "cache_read_tokens": 1,
             "cache_creation_tokens": 1, "cost_usd": spend["cost_usd"], "cost_basis": spend["cost_basis"]}
            for spend in payload["spend_by_model"]  # type: ignore[union-attr]
        ]
        records_file.write_text(json.dumps(payload) + "\n", encoding="utf-8")

    def test_a_run_whose_changes_no_longer_apply_is_reported_and_left_as_it_was(self) -> None:
        case: EvalCase = make_case(self.root / "cases", "fixes", "fix")
        stored: RunRecord = self.run_live(case)
        (case.directory / "files" / "answer.txt").write_text("already here\n", encoding="utf-8")
        (case.directory / "graders" / "grade.py").write_text(LENIENT_GRADER, encoding="utf-8")

        result: RegradeResult = self.regrade(stored, case)

        assert isinstance(result, LeftAsItWas), result
        self.assertIn("answer.txt", result.reason)
        self.assert_left_as_it_was(stored)

    def test_a_run_without_its_transcript_is_reported_and_left_as_it_was(self) -> None:
        case: EvalCase = make_case(self.root / "cases", "fixes", "fix")
        stored: RunRecord = self.run_live(case)
        self.store.transcript_file(stored.key.run_id).unlink()

        result: RegradeResult = self.regrade(stored, case)

        self.assertEqual(result, LeftAsItWas(run_id=stored.key.run_id, reason="the transcript is missing"))
        self.assert_left_as_it_was(stored)

    def test_a_run_whose_case_is_not_found_is_reported_and_left_as_it_was(self) -> None:
        stored: RunRecord = self.run_live(make_case(self.root / "cases", "fixes", "fix"))

        result: RegradeResult = self.regrade(stored, None)

        self.assertEqual(result, LeftAsItWas(run_id=stored.key.run_id, reason="the case is not in the given case folders"))
        self.assert_left_as_it_was(stored)

    def test_a_grading_script_that_now_breaks_leaves_the_run_as_it_was(self) -> None:
        case: EvalCase = make_case(self.root / "cases", "fixes", "fix")
        stored: RunRecord = self.run_live(case)
        (case.directory / "graders" / "grade.py").write_text(BROKEN_GRADER, encoding="utf-8")

        result: RegradeResult = self.regrade(stored, case)

        assert isinstance(result, LeftAsItWas), result
        self.assertIn("exited with 4", result.reason)
        self.assert_left_as_it_was(stored)

    def assert_left_as_it_was(self, stored: RunRecord) -> None:
        run_id: str = stored.key.run_id
        self.assertEqual(self.store.load_records(), [stored])
        self.assertTrue(self.store.grade_file(run_id).is_file())
        self.assertFalse(self.superseded.grade_file(run_id).exists())
        self.assertEqual(list(self.store.work_root.iterdir()), [])

    def test_a_regrade_spends_nothing_so_a_continued_batch_does_not_count_it_against_its_budget(self) -> None:
        case: EvalCase = make_case(self.root / "cases", "fixes", "fix")
        other_case: EvalCase = make_case(self.root / "cases", "more", "fix")
        self.regrade(self.run_live(case), case)

        self.runner.run(SuitePlan(cases=(case, other_case), arms=(Arm.NO_SKILL,), repeats=1,
                                  budget=SuiteBudget(max_runs=2, max_cost_usd=100.0)))

        self.assertEqual(
            [(record.key.case, record.regraded) for record in self.store.load_records()],
            [("fixes", False), ("fixes", True), ("more", False)],
        )


@unittest.skipUnless(YAML_IS_AVAILABLE, "PyYAML is not installed; install runner/requirements.txt to run cases from folders")
class RegradeCommandLineTest(unittest.TestCase):
    def setUp(self) -> None:
        self._scratch: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
        self.addCleanup(self._scratch.cleanup)
        self.root: Path = Path(self._scratch.name).resolve()
        self.private_root: Path = self.root / "private"
        self.cases_dir: Path = self.root / "cases"
        self.store: RunStore = RunStore(self.private_root / "runs" / "s1")
        snapshot: ConfigSnapshot = take_config_snapshot(
            make_config_source(self.root), self.root / "snapshots", EVALUATED_SKILL_NAME
        )
        runner: SuiteRunner = SuiteRunner(
            harness=make_harness(self.root), store=self.store, snapshot=snapshot,
            skill_package_dir=make_skill_package(self.root),
        )
        cases: tuple[EvalCase, ...] = (self.write_case("idles", "noop"), self.write_case("fixes", "fix"))
        runner.run(SuitePlan(cases=cases, arms=(Arm.NO_SKILL,), repeats=1, budget=GENEROUS))

    def write_case(self, name: str, scenario: str) -> EvalCase:
        from delegation_eval.case_loader import load_case
        from tests.test_case_loader import write_case

        prompt: str = (
            "---\ntags: [t]\nmax_turns: 5\ntimeout_seconds: 30\nallowed_tools: [Read, Write, Agent]\n---\n\n"
            f"FAKE:{scenario} please\n"
        )
        case_dir: Path = write_case(self.cases_dir, name, prompt=prompt)
        (case_dir / "graders").mkdir()
        (case_dir / "graders" / "grade.py").write_text(GRADER_SOURCE, encoding="utf-8")
        return load_case(case_dir)

    def run_regrade(self, *extra: str) -> tuple[int, str]:
        import regrade_runs

        arguments: list[str] = [
            "--private-root", str(self.private_root), "--suite-id", "s1", "--cases-dir", str(self.cases_dir), *extra
        ]
        output: io.StringIO = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code: int = regrade_runs.main(arguments)
        return exit_code, output.getvalue()

    def test_the_tool_prints_each_runs_old_and_new_outcome_and_the_checks_that_changed(self) -> None:
        (self.cases_dir / "idles" / "graders" / "grade.py").write_text(LENIENT_GRADER, encoding="utf-8")

        exit_code, output = self.run_regrade()

        self.assertEqual(exit_code, 0)
        self.assertIn("idles__no_skill__r1: failed -> passed; answer-is-fixed: failed -> passed", output)
        self.assertIn("fixes__no_skill__r1: passed -> passed; no check changed", output)
        self.assertIn("regraded 2, left as they were 0", output)
        self.assertIn(f"superseded files: {self.private_root / 'runs' / 's1' / 'superseded'}", output)

    def test_only_the_named_cases_are_regraded(self) -> None:
        exit_code, output = self.run_regrade("--case", "fixes")

        self.assertEqual(exit_code, 0)
        self.assertNotIn("idles", output)
        self.assertEqual(len(self.store.load_records()), 3)

    def test_a_run_left_as_it_was_makes_the_tool_exit_non_zero(self) -> None:
        self.store.transcript_file("fixes__no_skill__r1").unlink()

        exit_code, output = self.run_regrade()

        self.assertEqual(exit_code, 1)
        self.assertIn("fixes__no_skill__r1: left as it was: the transcript is missing", output)
        self.assertIn("regraded 1, left as they were 1", output)

    def test_a_named_case_that_cannot_be_loaded_is_reported_for_each_of_its_runs(self) -> None:
        (self.cases_dir / "idles").rename(self.root / "idles-moved-away")

        exit_code, output = self.run_regrade("--case", "idles")

        self.assertEqual(exit_code, 1)
        self.assertIn("idles__no_skill__r1: left as it was: the case is not in the given case folders", output)


if __name__ == "__main__":
    unittest.main()
