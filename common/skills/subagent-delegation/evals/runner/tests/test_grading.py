import json
import tempfile
import unittest
from pathlib import Path

from delegation_eval.grading import GradeResult, GradingError, grade, read_grade_result

SCRIPT_TEMPLATE: str = '''
import sys
from pathlib import Path

out: Path = Path(sys.argv[sys.argv.index("--out") + 1])
{body}
'''


class GradingContractTest(unittest.TestCase):
    def setUp(self) -> None:
        self._scratch: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
        self.addCleanup(self._scratch.cleanup)
        self.root: Path = Path(self._scratch.name).resolve()
        (self.root / "case" / "graders").mkdir(parents=True)
        (self.root / "tree").mkdir()

    def grade_with(self, body: str) -> GradeResult:
        (self.root / "case" / "graders" / "grade.py").write_text(SCRIPT_TEMPLATE.format(body=body), encoding="utf-8")
        return grade(
            case_dir=self.root / "case", workdir=self.root / "tree", final_message_file=self.root / "final.md",
            metrics_file=self.root / "metrics.json", result_file=self.root / "grade.json",
        )

    def verdict(self, payload: dict[str, object]) -> str:
        return f"out.write_text({json.dumps(json.dumps(payload))}, encoding='utf-8')"

    def test_reads_a_verdict_with_its_checks(self) -> None:
        result: GradeResult = self.grade_with(self.verdict({
            "passed": True,
            "checks": [
                {"id": "must", "passed": True, "required": True, "detail": "ok"},
                {"id": "nice", "passed": False, "required": False, "detail": "skipped"},
            ],
        }))

        self.assertTrue(result.passed)
        self.assertEqual([(check.id, check.passed, check.required) for check in result.checks], [("must", True, True), ("nice", False, False)])

    def test_a_script_that_fails_or_writes_nothing_has_no_verdict(self) -> None:
        with self.assertRaises(GradingError):
            self.grade_with("sys.exit(2)")
        with self.assertRaises(GradingError):
            self.grade_with("pass")

    def test_passed_must_agree_with_the_required_checks(self) -> None:
        with self.assertRaises(GradingError):
            self.grade_with(self.verdict({"passed": True, "checks": [{"id": "must", "passed": False, "required": True, "detail": ""}]}))

    def test_a_verdict_without_checks_or_with_malformed_checks_is_rejected(self) -> None:
        for payload in ({"passed": False, "checks": []}, {"passed": False, "checks": [{"id": "x", "passed": "no", "required": True}]}, {"checks": []}):
            with self.subTest(payload=payload):
                verdict_file: Path = self.root / "verdict.json"
                verdict_file.write_text(json.dumps(payload), encoding="utf-8")
                with self.assertRaises(GradingError):
                    read_grade_result(verdict_file)

    def test_a_case_without_a_grading_script_is_an_error(self) -> None:
        with self.assertRaises(GradingError):
            grade(self.root / "case", self.root / "tree", self.root / "f", self.root / "m", self.root / "r")


if __name__ == "__main__":
    unittest.main()
