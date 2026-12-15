"""Take finished runs out of a batch so `run_eval.py` runs them again.

Use it when a run says nothing about the agent because of the case itself: its fixture was
changed afterwards, or a limit set too low cut the session short. Each named run's records and
files move to `<batch>/superseded/<time>-<reason>/`, which keeps the same layout as a batch, and
the next `run_eval.py` on the batch runs it afresh. What the set-aside runs cost stays in the
superseded records and no longer counts toward the batch's cost limit.

Example:

  python3 set_aside_runs.py --private-root <private root> --suite-id tier1-opus \\
      --reason turn-limit-too-low --run stall-cache-invalidation__no_skill__r1

Do not set runs aside while `run_eval.py` is still adding runs to the batch.
"""

import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from delegation_eval.run_records import RunKey, RunRecord, RunStore

EXIT_RUN_NOT_FOUND: int = 1
REASON_PATTERN: re.Pattern[str] = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


def parse_arguments(arguments: list[str]) -> argparse.Namespace:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--private-root", type=Path, required=True, help="the folder run_eval.py keeps its batches in")
    parser.add_argument("--suite-id", required=True, help="name of the batch the runs belong to")
    parser.add_argument("--reason", type=reason_slug, required=True, help="why the runs are set aside, as lowercase words joined by hyphens; it names the folder that keeps them")
    parser.add_argument("--run", action="append", required=True, help="a run to set aside, as <case>__<arm>__r<repeat>; repeat for several")
    return parser.parse_args(arguments)


def reason_slug(value: str) -> str:
    if not REASON_PATTERN.fullmatch(value):
        raise argparse.ArgumentTypeError(f"must be lowercase words joined by hyphens, got {value!r}")
    return value


def keys_of_named_runs(records: list[RunRecord], run_ids: list[str]) -> list[RunKey]:
    """The key of each named run, or an error naming the runs the batch does not hold."""
    keys_by_run_id: dict[str, RunKey] = {record.key.run_id: record.key for record in records}
    unknown: list[str] = [run_id for run_id in run_ids if run_id not in keys_by_run_id]
    if unknown:
        raise LookupError("the batch holds no run named " + ", ".join(unknown))
    return [keys_by_run_id[run_id] for run_id in dict.fromkeys(run_ids)]


def main(arguments: list[str]) -> int:
    options: argparse.Namespace = parse_arguments(arguments)
    store: RunStore = RunStore(options.private_root / "runs" / options.suite_id)
    try:
        keys: list[RunKey] = keys_of_named_runs(store.load_records(), options.run)
    except LookupError as error:
        print(error)
        return EXIT_RUN_NOT_FOUND

    label: str = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + options.reason
    superseded: RunStore = store.superseded(label)
    cost_set_aside: float = 0.0
    for key in keys:
        moved: list[RunRecord] = store.set_aside(key, superseded)
        cost_set_aside += sum(record.cost_usd or 0.0 for record in moved if not record.regraded)
        print(f"{key.run_id}: set aside ({', '.join(record.outcome.value for record in moved)})")
    print(f"superseded files: {superseded.directory}")
    print(f"set aside {len(keys)} runs that cost ${cost_set_aside:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
