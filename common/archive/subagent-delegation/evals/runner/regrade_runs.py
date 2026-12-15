"""Judge stored runs again with their cases' current grading scripts, without calling the model.

Each selected run's work tree is rebuilt from its case and its stored changes, its stored
transcript is read again, and the case's grading script runs on the result. The new verdict
becomes the run's latest record, which reports use; the judgment it replaces is kept under
`<batch>/superseded/<time of this regrade>/`, and the replaced record stays in `records.jsonl`.

Example:

  python3 regrade_runs.py --private-root <private root> --suite-id tier1-opus \\
      --cases-dir ../cases --cases-dir <private cases> --case coexist-grill-with-tree

Do not regrade a batch while `run_eval.py` is still adding runs to it.
"""

import argparse
import sys
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from delegation_eval.case_loader import discover_cases
from delegation_eval.cases import EvalCase
from delegation_eval.regrade import CheckChange, LeftAsItWas, Regraded, RegradeResult, Regrader
from delegation_eval.run_records import RunRecord, RunStore
from delegation_eval.statistics import final_records
from run_eval import PUBLIC_CASES_DIR, SKILL_PACKAGE_DIR

EXIT_RUNS_LEFT: int = 1
EXIT_NO_RECORDS: int = 2


def parse_arguments(arguments: list[str]) -> argparse.Namespace:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--private-root", type=Path, required=True, help="the folder run_eval.py keeps its batches in")
    parser.add_argument("--suite-id", required=True, help="name of the batch to regrade")
    parser.add_argument("--cases-dir", type=Path, action="append", help="folder of case folders; repeat to merge several (default: the public cases)")
    parser.add_argument("--case", action="append", help="regrade only this case's runs; repeat for several (default: every run whose case loads)")
    return parser.parse_args(arguments)


def select_runs(
    records: Sequence[RunRecord], cases: Sequence[EvalCase], named_cases: Sequence[str] | None
) -> list[tuple[RunRecord, EvalCase | None]]:
    """The latest final record of each run of the named cases, or of every case that loaded."""
    cases_by_name: dict[str, EvalCase] = {case.name: case for case in cases}
    wanted: set[str] = set(named_cases) if named_cases else set(cases_by_name)
    return [
        (record, cases_by_name.get(record.key.case))
        for record in final_records(records)
        if record.key.case in wanted
    ]


def describe(result: RegradeResult) -> str:
    if isinstance(result, LeftAsItWas):
        return f"{result.run_id}: left as it was: {result.reason}"
    changes: str = "; ".join(_describe_check(change) for change in result.changed_checks) or "no check changed"
    return f"{result.run_id}: {result.old_outcome.value} -> {result.new_outcome.value}; {changes}"


def _describe_check(change: CheckChange) -> str:
    return f"{change.check_id}: {_check_state(change.passed_before)} -> {_check_state(change.passed_after)}"


def _check_state(passed: bool | None) -> str:
    if passed is None:
        return "absent"
    return "passed" if passed else "failed"


def main(arguments: list[str]) -> int:
    options: argparse.Namespace = parse_arguments(arguments)
    store: RunStore = RunStore(options.private_root / "runs" / options.suite_id)
    records: list[RunRecord] = store.load_records()
    if not records:
        print(f"no run records under {options.private_root / 'runs' / options.suite_id}")
        return EXIT_NO_RECORDS
    cases: tuple[EvalCase, ...] = discover_cases(options.cases_dir or [PUBLIC_CASES_DIR])
    label: str = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    superseded: RunStore = store.superseded(label)
    regrader: Regrader = Regrader(store=store, superseded=superseded, evaluated_skill_name=SKILL_PACKAGE_DIR.name)

    results: list[RegradeResult] = []
    for record, case in select_runs(records, cases, options.case):
        result: RegradeResult = regrader.regrade(record, case)
        print(describe(result), flush=True)
        results.append(result)

    regraded_count: int = sum(1 for result in results if isinstance(result, Regraded))
    if regraded_count:
        print(f"superseded files: {superseded.directory}")
    print(f"regraded {regraded_count}, left as they were {len(results) - regraded_count}")
    return EXIT_RUNS_LEFT if regraded_count < len(results) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
