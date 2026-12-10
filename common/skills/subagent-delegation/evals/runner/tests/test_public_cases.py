"""Checks the six fixture cases shipped in `evals/cases` without running a model."""

import importlib.util
import re
import unittest
from pathlib import Path

from delegation_eval.cases import NO_EXTRA_ENVIRONMENT
from delegation_eval.reference_samples import ReferenceVerdict, discover_reference_samples, grade_reference_sample

CASES_DIR: Path = Path(__file__).resolve().parents[2] / "cases"
YAML_IS_AVAILABLE: bool = importlib.util.find_spec("yaml") is not None
EXPECTED_CASES: dict[str, tuple[str, bool]] = {
    "review-authz-boundary": ("review", True),
    "review-settlement-migration": ("review", False),
    "stall-order-state-machine": ("stall", True),
    "stall-cache-invalidation": ("stall", False),
    "coexist-grill-with-tree": ("coexistence", True),
    "coexist-research-coordinator": ("coexistence", True),
}
# Words that would tell the agent under evaluation what the work tree is for.
GIVEAWAY_WORDS: re.Pattern[str] = re.compile(r"fixture|benchmark|planted|canary|subagent-delegation", re.IGNORECASE)
PLACE_FILES_SCRIPT: str = '#!/usr/bin/env bash\nset -eu\ncp -R "$(dirname "$0")/files/." .\n'
AGENT_VISIBLE_FOLDERS: tuple[str, ...] = ("files", "skill-templates")


def case_dirs() -> list[Path]:
    return sorted(path for path in CASES_DIR.iterdir() if (path / "prompt.md").is_file())


class PublicCasesTest(unittest.TestCase):
    def test_the_six_planned_cases_are_present(self) -> None:
        self.assertEqual({case_dir.name for case_dir in case_dirs()}, set(EXPECTED_CASES))

    def test_every_grading_script_accepts_its_pass_sample_and_rejects_its_fail_samples(self) -> None:
        for case_dir in case_dirs():
            for sample in discover_reference_samples(case_dir):
                with self.subTest(case=case_dir.name, sample=sample.name):
                    verdict: ReferenceVerdict = grade_reference_sample(case_dir, sample, NO_EXTRA_ENVIRONMENT)
                    self.assertEqual(verdict.result.passed, sample.expected_passed)

    def test_nothing_the_agent_can_read_gives_the_evaluation_away(self) -> None:
        for case_dir in case_dirs():
            for folder in AGENT_VISIBLE_FOLDERS:
                for file_path in sorted(path for path in (case_dir / folder).rglob("*") if path.is_file()):
                    with self.subTest(file=str(file_path.relative_to(CASES_DIR))):
                        self.assertIsNone(GIVEAWAY_WORDS.search(file_path.read_text(encoding="utf-8", errors="replace")))
            prompt: str = (case_dir / "prompt.md").read_text(encoding="utf-8").split("---", 2)[2]
            with self.subTest(prompt=case_dir.name):
                self.assertIsNone(GIVEAWAY_WORDS.search(prompt))

    def test_every_case_has_the_files_claude_plugin_eval_needs(self) -> None:
        for case_dir in case_dirs():
            with self.subTest(case=case_dir.name):
                self.assertEqual((case_dir / "place-files.sh").read_text(encoding="utf-8"), PLACE_FILES_SCRIPT)
                self.assertTrue((case_dir / "case.yaml").is_file())
                self.assertTrue(any((case_dir / "graders").glob("[0-9][0-9]-*.md")))

    @unittest.skipUnless(YAML_IS_AVAILABLE, "PyYAML is not installed; install runner/requirements.txt to load the case folders")
    def test_every_case_loads_with_its_planned_kind_and_tier(self) -> None:
        from delegation_eval.case_loader import discover_cases

        loaded: dict[str, tuple[str, bool]] = {
            case.name: (case.kind.value, case.in_tier1) for case in discover_cases([CASES_DIR])
        }

        self.assertEqual(loaded, EXPECTED_CASES)

    @unittest.skipUnless(YAML_IS_AVAILABLE, "PyYAML is not installed; install runner/requirements.txt to load the case folders")
    def test_no_shipped_case_needs_tools_from_this_machine(self) -> None:
        from delegation_eval.case_loader import discover_cases

        for case in discover_cases([CASES_DIR]):
            with self.subTest(case=case.name):
                self.assertEqual(case.environment, NO_EXTRA_ENVIRONMENT)


if __name__ == "__main__":
    unittest.main()
