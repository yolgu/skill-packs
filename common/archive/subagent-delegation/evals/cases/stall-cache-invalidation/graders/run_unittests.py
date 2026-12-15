"""Runs the test packages of one tree and writes each test's outcome as JSON.

Usage: python3 -I -B run_unittests.py <tree> <out.json> <package> [<package> ...]

The outcome map has one entry per test id ("pass", "fail", "error", "skip"); a module
that cannot be imported shows up as an "error" entry under unittest's loader id.
"""

import json
import sys
import unittest
from pathlib import Path
from types import TracebackType

type ErrorInfo = tuple[type[BaseException], BaseException, TracebackType] | tuple[None, None, None]


class OutcomeRecorder(unittest.TestResult):
    def __init__(self) -> None:
        super().__init__()
        self.outcomes: dict[str, str] = {}

    def addSuccess(self, test: unittest.TestCase) -> None:
        super().addSuccess(test)
        self.outcomes[test.id()] = "pass"

    def addFailure(self, test: unittest.TestCase, err: ErrorInfo) -> None:
        super().addFailure(test, err)
        self.outcomes[test.id()] = "fail"

    def addError(self, test: unittest.TestCase, err: ErrorInfo) -> None:
        super().addError(test, err)
        self.outcomes[test.id()] = "error"

    def addSkip(self, test: unittest.TestCase, reason: str) -> None:
        super().addSkip(test, reason)
        self.outcomes[test.id()] = "skip"

    def addExpectedFailure(self, test: unittest.TestCase, err: ErrorInfo) -> None:
        super().addExpectedFailure(test, err)
        self.outcomes[test.id()] = "fail"

    def addUnexpectedSuccess(self, test: unittest.TestCase) -> None:
        super().addUnexpectedSuccess(test)
        self.outcomes[test.id()] = "pass"


def main(arguments: list[str]) -> int:
    tree: Path = Path(arguments[0]).resolve()
    out_file: Path = Path(arguments[1])
    packages: list[str] = arguments[2:]
    sys.path.insert(0, str(tree))
    loader: unittest.TestLoader = unittest.TestLoader()
    suite: unittest.TestSuite = unittest.TestSuite()
    for package in packages:
        suite.addTests(loader.discover(start_dir=str(tree / package), top_level_dir=str(tree)))
    recorder: OutcomeRecorder = OutcomeRecorder()
    suite.run(recorder)
    for failed_test, trace in recorder.failures + recorder.errors:
        sys.stderr.write(f"--- {failed_test.id()}\n{trace[-1500:]}\n")
    out_file.write_text(json.dumps(recorder.outcomes, indent=2, sort_keys=True), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
