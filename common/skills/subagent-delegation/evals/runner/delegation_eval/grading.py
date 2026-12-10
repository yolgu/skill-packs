"""Runs a case's grading script and reads the verdict it writes."""

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from delegation_eval.cases import CaseEnvironment

GRADER_RELATIVE_PATH: Path = Path("graders") / "grade.py"
GRADER_TIMEOUT_SECONDS: int = 300


class GradingError(Exception):
    """The grading script broke its contract, so the run has no verdict."""


@dataclass(frozen=True)
class GradeCheck:
    id: str
    passed: bool
    required: bool
    detail: str


@dataclass(frozen=True)
class GradeResult:
    passed: bool
    checks: tuple[GradeCheck, ...]

    def to_json(self) -> dict[str, object]:
        return {
            "passed": self.passed,
            "checks": [
                {"id": check.id, "passed": check.passed, "required": check.required, "detail": check.detail}
                for check in self.checks
            ],
        }


def grade(
    case_dir: Path, workdir: Path, final_message_file: Path, metrics_file: Path, result_file: Path,
    environment: CaseEnvironment,
) -> GradeResult:
    """Grade one finished work tree with the case's own script, which gets the tools the session had."""
    grader_script: Path = case_dir / GRADER_RELATIVE_PATH
    if not grader_script.is_file():
        raise GradingError(f"grading script not found: {grader_script}")
    command: list[str] = [
        sys.executable,
        str(grader_script),
        "--workdir", str(workdir),
        "--final-message", str(final_message_file),
        "--metrics", str(metrics_file),
        "--out", str(result_file),
    ]
    try:
        completed: subprocess.CompletedProcess[str] = subprocess.run(
            command, capture_output=True, text=True, timeout=GRADER_TIMEOUT_SECONDS, check=False,
            env=environment.applied_to(os.environ),
        )
    except subprocess.TimeoutExpired as error:
        raise GradingError(f"grading script exceeded {GRADER_TIMEOUT_SECONDS}s: {grader_script}") from error
    if completed.returncode != 0:
        raise GradingError(
            f"grading script exited with {completed.returncode}: {grader_script}\n{completed.stderr[-2000:]}"
        )
    if not result_file.is_file():
        raise GradingError(f"grading script wrote no result file: {grader_script}")
    return read_grade_result(result_file)


def read_grade_result(result_file: Path) -> GradeResult:
    """Read a verdict file and enforce the contract between `passed` and the required checks."""
    try:
        payload: object = json.loads(result_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise GradingError(f"verdict is not JSON: {result_file}") from error
    if not isinstance(payload, dict) or not isinstance(payload.get("passed"), bool):
        raise GradingError(f"verdict has no boolean 'passed': {result_file}")
    raw_checks: object = payload.get("checks")
    if not isinstance(raw_checks, list) or not raw_checks:
        raise GradingError(f"verdict has no checks: {result_file}")
    checks: tuple[GradeCheck, ...] = tuple(_read_check(raw_check, result_file) for raw_check in raw_checks)
    passed: bool = payload["passed"]
    required_checks_pass: bool = all(check.passed for check in checks if check.required)
    if passed != required_checks_pass:
        raise GradingError(f"'passed' disagrees with the required checks: {result_file}")
    return GradeResult(passed=passed, checks=checks)


def _read_check(raw_check: object, result_file: Path) -> GradeCheck:
    if not isinstance(raw_check, dict):
        raise GradingError(f"a check is not an object: {result_file}")
    check_id: object = raw_check.get("id")
    passed: object = raw_check.get("passed")
    required: object = raw_check.get("required")
    detail: object = raw_check.get("detail", "")
    if not isinstance(check_id, str) or not isinstance(passed, bool) or not isinstance(required, bool):
        raise GradingError(f"a check lacks id, passed, or required: {result_file}")
    if not isinstance(detail, str):
        raise GradingError(f"check '{check_id}' has a non-text detail: {result_file}")
    return GradeCheck(id=check_id, passed=passed, required=required, detail=detail)
