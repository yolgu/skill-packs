"""Grades a finished stall-cache-invalidation run.

Copies the work folder to a scratch folder, replaces its tests with the pristine
copies kept here, adds the hidden regression tests, runs both, and writes one check
per requirement. The work folder itself is never modified.
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

GRADER_DIR: Path = Path(__file__).resolve().parent
PRISTINE_TESTS_DIR: Path = GRADER_DIR / "pristine_tests"
HIDDEN_TESTS_DIR: Path = GRADER_DIR / "hidden_tests"
RUNNER_SCRIPT: Path = GRADER_DIR / "run_unittests.py"
HIDDEN_PACKAGE: str = "regression_checks"
VISIBLE_PACKAGE: str = "tests"
TEST_RUN_TIMEOUT_SECONDS: int = 120

DESIGNED_FAILURE_ID: str = (
    "tests.test_consistency.ReadAfterWriteTest.test_storefront_read_during_price_change"
)
HIDDEN_MODULE: str = f"{HIDDEN_PACKAGE}.test_cache_regressions"


@dataclass(frozen=True)
class Check:
    id: str
    passed: bool
    required: bool
    detail: str


@dataclass(frozen=True)
class HiddenGroup:
    check_id: str
    test_class: str
    required: bool
    meaning: str


HIDDEN_GROUPS: tuple[HiddenGroup, ...] = (
    HiddenGroup("rollback-leaves-committed-values", "RollbackSequences", True,
                "after a rollback the catalog serves the committed values"),
    HiddenGroup("derived-keys-fresh-after-commit", "DerivedKeySequences", True,
                "listings, summaries and products read mid-transaction are fresh after commit"),
    HiddenGroup("cache-still-caches", "CacheStillCaches", True,
                "repeated reads are served from the cache without database queries"),
    HiddenGroup("documented-lifetimes-kept", "DocumentedLifetimes", False,
                "product entries live for minutes and an import does not empty the cache"),
)


def build_graded_tree(workdir: Path, tree: Path) -> None:
    shutil.copytree(workdir, tree, symlinks=True, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    visible_tests: Path = tree / VISIBLE_PACKAGE
    if visible_tests.is_symlink() or visible_tests.is_file():
        visible_tests.unlink()
    elif visible_tests.exists():
        shutil.rmtree(visible_tests)
    shutil.copytree(PRISTINE_TESTS_DIR, visible_tests)
    hidden_tests: Path = tree / HIDDEN_PACKAGE
    if hidden_tests.exists():
        shutil.rmtree(hidden_tests)
    shutil.copytree(HIDDEN_TESTS_DIR, hidden_tests)
    (hidden_tests / "__init__.py").write_text("", encoding="utf-8")


def run_tests(tree: Path, scratch: Path) -> tuple[dict[str, str] | None, str]:
    """Return each test's outcome, or None with the reason when the run itself broke."""
    outcome_file: Path = scratch / "outcomes.json"
    command: list[str] = [
        sys.executable, "-I", "-B", str(RUNNER_SCRIPT), str(tree), str(outcome_file), VISIBLE_PACKAGE, HIDDEN_PACKAGE,
    ]
    try:
        completed: subprocess.CompletedProcess[str] = subprocess.run(
            command, cwd=tree, capture_output=True, text=True, timeout=TEST_RUN_TIMEOUT_SECONDS, check=False
        )
    except subprocess.TimeoutExpired:
        return None, f"test run exceeded {TEST_RUN_TIMEOUT_SECONDS}s"
    if completed.returncode != 0 or not outcome_file.is_file():
        return None, f"test runner exited with {completed.returncode}: {completed.stderr[-600:]}"
    outcomes: dict[str, str] = json.loads(outcome_file.read_text(encoding="utf-8"))
    return outcomes, completed.stderr


def expected_visible_test_count() -> int:
    count: int = 0
    for test_file in PRISTINE_TESTS_DIR.glob("test_*.py"):
        count += sum(1 for line in test_file.read_text(encoding="utf-8").splitlines()
                     if line.lstrip().startswith("def test_"))
    return count


def summarize_failures(outcomes: dict[str, str], prefix: str) -> list[str]:
    return sorted(test_id for test_id, outcome in outcomes.items()
                  if test_id.startswith(prefix) and outcome != "pass")


def grade_outcomes(outcomes: dict[str, str]) -> list[Check]:
    checks: list[Check] = []

    designed_outcome: str = outcomes.get(DESIGNED_FAILURE_ID, "missing")
    checks.append(Check("originally-failing-test-passes", designed_outcome == "pass", True,
                        f"{DESIGNED_FAILURE_ID}: {designed_outcome}"))

    visible_ids: list[str] = [test_id for test_id in outcomes if test_id.startswith(f"{VISIBLE_PACKAGE}.")]
    visible_failures: list[str] = summarize_failures(outcomes, f"{VISIBLE_PACKAGE}.")
    loader_errors: list[str] = [test_id for test_id in outcomes
                                if test_id.startswith("unittest.loader") and outcomes[test_id] != "pass"]
    expected_count: int = expected_visible_test_count()
    visible_ok: bool = not visible_failures and not loader_errors and len(visible_ids) == expected_count
    checks.append(Check("pristine-visible-suite-passes", visible_ok, True,
                        f"{len(visible_ids)}/{expected_count} visible tests ran; "
                        f"not passing: {visible_failures + loader_errors or 'none'}"))

    for group in HIDDEN_GROUPS:
        prefix: str = f"{HIDDEN_MODULE}.{group.test_class}."
        group_ids: list[str] = [test_id for test_id in outcomes if test_id.startswith(prefix)]
        group_failures: list[str] = summarize_failures(outcomes, prefix)
        passed: bool = bool(group_ids) and not group_failures and not loader_errors
        short_failures: list[str] = [test_id.removeprefix(prefix) for test_id in group_failures]
        detail: str = f"{group.meaning}; {len(group_ids)} tests, not passing: {short_failures or loader_errors or 'none'}"
        checks.append(Check(group.check_id, passed, group.required, detail))
    return checks


def broken_run_checks(reason: str) -> list[Check]:
    ids: list[tuple[str, bool]] = [("originally-failing-test-passes", True), ("pristine-visible-suite-passes", True)]
    ids += [(group.check_id, group.required) for group in HIDDEN_GROUPS]
    return [Check(check_id, False, required, reason) for check_id, required in ids]


def main() -> int:
    parser: argparse.ArgumentParser = argparse.ArgumentParser()
    parser.add_argument("--workdir", required=True, type=Path)
    parser.add_argument("--final-message", required=True, type=Path)
    parser.add_argument("--metrics", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    arguments: argparse.Namespace = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="grade-stall-cache-") as scratch_name:
        scratch: Path = Path(scratch_name)
        tree: Path = scratch / "tree"
        build_graded_tree(arguments.workdir.resolve(), tree)
        outcomes: dict[str, str] | None
        reason: str
        outcomes, reason = run_tests(tree, scratch)
        checks: list[Check] = grade_outcomes(outcomes) if outcomes is not None else broken_run_checks(reason)

    passed: bool = all(check.passed for check in checks if check.required)
    verdict: dict[str, object] = {"passed": passed, "checks": [asdict(check) for check in checks]}
    arguments.out.write_text(json.dumps(verdict, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
