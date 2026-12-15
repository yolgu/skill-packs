"""Runs the command-line scripts end to end against the fake CLI."""

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

import report
import run_trigger_eval
from tests.support import FAKE_CLAUDE, make_config_source, make_harness

YAML_IS_AVAILABLE: bool = importlib.util.find_spec("yaml") is not None


class CommandLineTest(unittest.TestCase):
    def setUp(self) -> None:
        self._scratch: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
        self.addCleanup(self._scratch.cleanup)
        self.root: Path = Path(self._scratch.name).resolve()
        self.token_file: Path = make_harness(self.root).token_file
        self.config_dir: Path = make_config_source(self.root)
        self.private_root: Path = self.root / "private"

    def common_arguments(self) -> list[str]:
        return [
            "--private-root", str(self.private_root), "--claude-bin", str(FAKE_CLAUDE),
            "--token-file", str(self.token_file), "--model", "claude-opus-5-5", "--config-dir", str(self.config_dir),
        ]

    def run_script(self, main: object, arguments: list[str]) -> tuple[int, str]:
        output: io.StringIO = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code: int = main(arguments)  # type: ignore[operator]
        return exit_code, output.getvalue()

    def test_trigger_evaluation_decides_each_request_scores_them_and_resumes(self) -> None:
        queries_file: Path = self.root / "queries.json"
        queries: list[dict[str, object]] = [
            {"type": "considers-delegation", "query": "FAKE:skill-then-skill split the survey", "should_trigger": True},
            {"type": "simple-direct", "query": "FAKE:skill-then-read rename a variable", "should_trigger": False},
        ]
        queries_file.write_text(json.dumps(queries), encoding="utf-8")
        arguments: list[str] = [*self.common_arguments(), "--run-id", "t1", "--queries", str(queries_file), "--repeats", "1"]

        exit_code, output = self.run_script(run_trigger_eval.main, arguments)

        self.assertEqual(exit_code, 0)
        self.assertIn("queries right: 2/2", output)
        self.assertIn("false-trigger rate (loaded on requests that should not): 0%", output)
        results_file: Path = self.private_root / "trigger-runs" / "t1" / "results.jsonl"
        self.assertEqual(len(results_file.read_text(encoding="utf-8").splitlines()), 2)
        self.assertEqual(list((self.private_root / "trigger-runs" / "t1" / "work").iterdir()), [])

        self.run_script(run_trigger_eval.main, arguments)
        self.assertEqual(len(results_file.read_text(encoding="utf-8").splitlines()), 2)

    @unittest.skipUnless(YAML_IS_AVAILABLE, "PyYAML is not installed; install runner/requirements.txt to run cases from folders")
    def test_evaluation_runs_case_folders_and_the_report_reads_the_batch(self) -> None:
        import run_eval
        from tests.support import GRADER_SOURCE
        from tests.test_case_loader import write_case

        case_dir: Path = write_case(
            self.root / "cases", "tiny-fix",
            prompt="---\ntags: [t]\nmax_turns: 5\ntimeout_seconds: 30\nallowed_tools: [Read, Write, Agent]\n---\n\nFAKE:fix please\n",
        )
        (case_dir / "graders").mkdir()
        (case_dir / "graders" / "grade.py").write_text(GRADER_SOURCE, encoding="utf-8")
        arguments: list[str] = [*self.common_arguments(), "--suite-id", "s1", "--cases-dir", str(self.root / "cases")]

        exit_code, output = self.run_script(run_eval.main, arguments)

        self.assertEqual(exit_code, 0)
        self.assertIn("stopped: finished", output)
        self.assertIn("'passed': 2", output)
        report_code, report_text = self.run_script(report.main, ["--suite-dir", str(self.private_root / "runs" / "s1")])
        self.assertEqual(report_code, 0)
        self.assertIn("| tiny-fix | stall | worthwhile | 1/1 | 1/1 |", report_text)

    def test_the_report_says_so_when_a_batch_has_no_runs(self) -> None:
        exit_code, output = self.run_script(report.main, ["--suite-dir", str(self.root / "missing")])

        self.assertEqual(exit_code, 2)
        self.assertIn("no run records", output)


if __name__ == "__main__":
    unittest.main()
