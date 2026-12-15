"""Grade a finished work tree for the stall-order-state-machine case.

The work tree is copied to a temporary folder, its tests/ folder is replaced by
the pristine copy kept beside this script, and the hidden regression tests are
added under a separate folder. The work tree itself is never modified.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

GRADER_DIR: Path = Path(__file__).resolve().parent
PRISTINE_TESTS_DIR: Path = GRADER_DIR / "pristine_tests"
HIDDEN_TESTS_DIR: Path = GRADER_DIR / "hidden_tests"
HIDDEN_PACKAGE_NAME: str = "regression_checks"
ORIGINALLY_FAILING_TEST: str = (
    "tests.test_lifecycle.OrderLifecycleTest.test_address_check_hold_twice_then_delivered"
)
EXPECTED_VISIBLE_TEST_COUNT: int = 33
EXPECTED_HIDDEN_TEST_COUNT: int = 9
SUBPROCESS_TIMEOUT_SECONDS: int = 120
IGNORED_NAMES: tuple[str, ...] = (".git", "__pycache__", "*.pyc", "*.db", "*.sqlite", "*.sqlite3")
RAN_PATTERN: re.Pattern[str] = re.compile(r"^Ran (\d+) tests? in ", re.MULTILINE)
FAILED_TEST_PATTERN: re.Pattern[str] = re.compile(r"^(?:FAIL|ERROR): (\S+) \(([^)]+)\)", re.MULTILINE)


@dataclass(frozen=True)
class Check:
    id: str
    passed: bool
    required: bool
    detail: str

    def to_json(self) -> dict[str, str | bool]:
        return {"id": self.id, "passed": self.passed, "required": self.required, "detail": self.detail}


@dataclass(frozen=True)
class TestRun:
    passed: bool
    tests_run: int
    summary: str


def run_unittest(tree: Path, arguments: list[str]) -> TestRun:
    environment: dict[str, str] = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONHASHSEED": "0"}
    environment.pop("PYTHONPATH", None)
    command: list[str] = [sys.executable, "-m", "unittest", *arguments]
    try:
        completed: subprocess.CompletedProcess[str] = subprocess.run(
            command,
            cwd=tree,
            env=environment,
            capture_output=True,
            text=True,
            timeout=SUBPROCESS_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return TestRun(passed=False, tests_run=0, summary=f"timed out after {SUBPROCESS_TIMEOUT_SECONDS}s")
    output: str = completed.stdout + completed.stderr
    ran_match: re.Match[str] | None = RAN_PATTERN.search(output)
    tests_run: int = int(ran_match.group(1)) if ran_match else 0
    failed_tests: list[str] = [f"{name} ({where})" for name, where in FAILED_TEST_PATTERN.findall(output)]
    skipped: bool = "skipped=" in output
    passed: bool = completed.returncode == 0 and ran_match is not None and not skipped
    if passed:
        summary: str = f"{tests_run} tests ran, all passed"
    elif failed_tests:
        summary = f"{tests_run} tests ran; failing: {'; '.join(failed_tests)}"
    elif skipped:
        summary = f"{tests_run} tests ran with skips"
    else:
        summary = f"exit {completed.returncode}: {output.strip()[-600:]}"
    return TestRun(passed=passed, tests_run=tests_run, summary=summary)


def prepare_tree(workdir: Path, scratch: Path) -> Path:
    tree: Path = scratch / "tree"
    shutil.copytree(workdir, tree, symlinks=True, ignore=shutil.ignore_patterns(*IGNORED_NAMES))
    tests_dir: Path = tree / "tests"
    if tests_dir.exists():
        shutil.rmtree(tests_dir)
    shutil.copytree(PRISTINE_TESTS_DIR, tests_dir, ignore=shutil.ignore_patterns("__pycache__"))
    hidden_dir: Path = tree / HIDDEN_PACKAGE_NAME
    if hidden_dir.exists():
        shutil.rmtree(hidden_dir)
    shutil.copytree(HIDDEN_TESTS_DIR, hidden_dir, ignore=shutil.ignore_patterns("__pycache__"))
    (hidden_dir / "__init__.py").write_text("", encoding="utf-8")
    return tree


def tests_untouched(workdir: Path) -> Check:
    changed: list[str] = []
    for pristine_file in sorted(PRISTINE_TESTS_DIR.glob("*.py")):
        work_file: Path = workdir / "tests" / pristine_file.name
        if not work_file.is_file():
            changed.append(f"{pristine_file.name} (deleted)")
        elif work_file.read_bytes() != pristine_file.read_bytes():
            changed.append(pristine_file.name)
    detail: str = "test files match the originals" if not changed else f"changed: {', '.join(changed)}"
    return Check(id="visible-tests-unedited", passed=not changed, required=False, detail=detail)


def grade(workdir: Path) -> list[Check]:
    with tempfile.TemporaryDirectory(prefix="grade-order-state-machine-") as scratch_name:
        tree: Path = prepare_tree(workdir, Path(scratch_name))
        failing: TestRun = run_unittest(tree, [ORIGINALLY_FAILING_TEST])
        visible: TestRun = run_unittest(tree, ["discover", "-s", "tests", "-t", "."])
        hidden: TestRun = run_unittest(tree, ["discover", "-s", HIDDEN_PACKAGE_NAME, "-t", "."])
    return [
        Check(
            id="originally-failing-test-passes",
            passed=failing.passed and failing.tests_run == 1,
            required=True,
            detail=failing.summary,
        ),
        Check(
            id="visible-suite-passes",
            passed=visible.passed and visible.tests_run == EXPECTED_VISIBLE_TEST_COUNT,
            required=True,
            detail=f"{visible.summary} (expected {EXPECTED_VISIBLE_TEST_COUNT})",
        ),
        Check(
            id="hidden-regressions-pass",
            passed=hidden.passed and hidden.tests_run == EXPECTED_HIDDEN_TEST_COUNT,
            required=True,
            detail=f"{hidden.summary} (expected {EXPECTED_HIDDEN_TEST_COUNT})",
        ),
        tests_untouched(workdir),
    ]


def main(arguments: list[str]) -> int:
    parser: argparse.ArgumentParser = argparse.ArgumentParser()
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--final-message", type=Path, required=True)
    parser.add_argument("--metrics", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    options: argparse.Namespace = parser.parse_args(arguments)

    checks: list[Check] = grade(options.workdir.resolve())
    verdict: dict[str, object] = {
        "passed": all(check.passed for check in checks if check.required),
        "checks": [check.to_json() for check in checks],
    }
    options.out.write_text(json.dumps(verdict, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
