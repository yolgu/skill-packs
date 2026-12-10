"""List the runs of one batch whose tool calls named a place outside their own folder.

Example:

  python3 audit_runs.py --suite-dir <private root>/runs/tier1-opus \\
      --watch <private root>/private-cases --watch <a repository a snapshot came from>

Exit code 1 means at least one run named a watched place, another run's folder, or an entry of a
shared temporary folder that an earlier run of the batch also named, so its result cannot be
trusted as it stands. A shared temporary entry only one run named is listed without failing.
"""

import argparse
import sys
from pathlib import Path

from delegation_eval.run_audit import OutsideReference, SharedTempReuse, find_outside_references, find_shared_temp_reuse
from delegation_eval.run_records import RunRecord, RunStore


def parse_arguments(arguments: list[str]) -> argparse.Namespace:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--suite-dir", type=Path, required=True)
    parser.add_argument(
        "--watch", type=Path, action="append", default=[],
        help="a place no run may name: a folder of cases, a repository a snapshot came from (repeatable)",
    )
    return parser.parse_args(arguments)


def main(arguments: list[str]) -> int:
    options: argparse.Namespace = parse_arguments(arguments)
    store: RunStore = RunStore(options.suite_dir.resolve())
    watched_places: list[Path] = [place.resolve() for place in options.watch]
    # A regrade record re-judges a session that already has its own record.
    records: list[RunRecord] = [record for record in store.load_records() if not record.regraded]
    isolation_is_intact: bool = True
    references_by_run: list[tuple[str, tuple[OutsideReference, ...]]] = []
    for record in records:
        run_id: str = record.key.run_id
        with store.transcript_file(run_id).open(encoding="utf-8") as transcript:
            references: tuple[OutsideReference, ...] = find_outside_references(
                transcript, run_folder=store.work_root / run_id, runs_folder=store.work_root, watched_places=watched_places
            )
        for reference in references:
            origin: str = " (subagent)" if reference.from_subagent else ""
            print(f"{run_id}: {reference.kind.value} {reference.tool_name} {reference.place}{origin}")
            isolation_is_intact = isolation_is_intact and not reference.kind.breaks_isolation
        references_by_run.append((run_id, references))
    reuses: tuple[SharedTempReuse, ...] = find_shared_temp_reuse(references_by_run)
    for reuse in reuses:
        print(f"{reuse.later_run_id}: reused shared-temp {reuse.entry} first named by {reuse.first_run_id}")
    isolation_is_intact = isolation_is_intact and not reuses
    print(f"{len(records)} runs audited; isolation {'intact' if isolation_is_intact else 'BROKEN'}")
    return 0 if isolation_is_intact else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
