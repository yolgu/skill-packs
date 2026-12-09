import os
import tempfile
import unittest
from pathlib import Path

from delegation_eval.headless_process import ProcessOutcome, run_headless
from delegation_eval.transcript import EndState, RunMetrics, parse_transcript_file
from tests.support import FAKE_CLAUDE


class HeadlessProcessTest(unittest.TestCase):
    def setUp(self) -> None:
        self._scratch: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
        self.addCleanup(self._scratch.cleanup)
        self.root: Path = Path(self._scratch.name).resolve()
        self.transcript_file: Path = self.root / "transcript.jsonl"

    def run_scenario(self, scenario: str, timeout_seconds: float, grace_seconds: float = 5.0, stop_on: str | None = None) -> ProcessOutcome:
        return run_headless(
            command=[str(FAKE_CLAUDE), "--print", f"FAKE:{scenario}", "--model", "claude-opus-5-5", "--allowedTools", "Read"],
            environment={"PATH": os.environ["PATH"], "CLAUDE_CONFIG_DIR": str(self.root)},
            working_dir=self.root,
            transcript_file=self.transcript_file,
            stderr_file=self.root / "stderr.txt",
            timeout_seconds=timeout_seconds,
            should_stop=(lambda line: stop_on in line) if stop_on is not None else None,
            interrupt_grace_seconds=grace_seconds,
        )

    def test_a_session_that_finishes_leaves_its_whole_transcript(self) -> None:
        outcome: ProcessOutcome = self.run_scenario("noop", timeout_seconds=20)

        self.assertEqual(outcome.exit_code, 0)
        self.assertFalse(outcome.timed_out)
        self.assertEqual(parse_transcript_file(self.transcript_file, timed_out=False).end_state, EndState.COMPLETED)

    def test_a_session_past_its_time_is_interrupted_and_its_closing_result_is_kept(self) -> None:
        outcome: ProcessOutcome = self.run_scenario("hang", timeout_seconds=1)

        self.assertTrue(outcome.timed_out)
        metrics: RunMetrics = parse_transcript_file(self.transcript_file, timed_out=outcome.timed_out)
        self.assertEqual(metrics.end_state, EndState.TIMEOUT)
        self.assertEqual(metrics.total_cost_usd, 0.3)

    def test_a_session_that_ignores_the_interrupt_is_killed_after_the_grace_period(self) -> None:
        outcome: ProcessOutcome = self.run_scenario("ignore-interrupt", timeout_seconds=1, grace_seconds=0.5)

        self.assertTrue(outcome.timed_out)
        self.assertLess(outcome.duration_seconds, 10)
        self.assertNotEqual(outcome.exit_code, 0)

    def test_an_observer_can_end_the_session_as_soon_as_a_line_settles_its_question(self) -> None:
        outcome: ProcessOutcome = self.run_scenario("skill-then-skill", timeout_seconds=20, grace_seconds=0.5, stop_on="subagent-delegation")

        self.assertTrue(outcome.stopped_by_observer)
        self.assertFalse(outcome.timed_out)
        self.assertLess(outcome.duration_seconds, 10)


if __name__ == "__main__":
    unittest.main()
