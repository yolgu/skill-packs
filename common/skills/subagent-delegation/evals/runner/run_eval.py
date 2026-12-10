"""Run evaluation cases under one or more arms and keep the results in a private folder.

Example (tier 1 on one model, both arms, one run per case):

  python3 run_eval.py --private-root <folder outside any repository> \\
      --claude-bin <pinned claude executable> --token-file <file with the login token> \\
      --model claude-opus-5-5 --suite-id tier1-opus --tier1-only

Running the same command again continues the batch where it stopped.
"""

import argparse
import shutil
import sys
from collections import Counter
from pathlib import Path

from delegation_eval.arms import Arm
from delegation_eval.case_loader import discover_cases
from delegation_eval.cases import EvalCase
from delegation_eval.claude_code import (
    HARNESS_NAME,
    PERMISSION_MODE,
    PINNED_VERSION,
    PRICE_BASIS,
    ClaudeCodeHarness,
)
from delegation_eval.config_snapshot import ConfigSnapshot, open_config_snapshot, take_config_snapshot
from delegation_eval.run_records import RunStore, SuiteIdentity
from delegation_eval.suite import StopReason, SuiteBudget, SuitePlan, SuiteRunner

SKILL_PACKAGE_DIR: Path = Path(__file__).resolve().parents[2]
PUBLIC_CASES_DIR: Path = Path(__file__).resolve().parents[1] / "cases"
MINIMUM_FREE_BYTES: int = 20 * 1024**3
EXIT_STOPPED_EARLY: int = 3


def parse_arguments(arguments: list[str]) -> argparse.Namespace:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--private-root", type=Path, required=True, help="folder for runs and configuration snapshots; keep it outside any repository")
    parser.add_argument("--claude-bin", type=Path, required=True, help=f"Claude Code {PINNED_VERSION} executable")
    parser.add_argument("--token-file", type=Path, required=True, help="file holding the login token, readable by its owner only")
    parser.add_argument("--model", required=True, help="model ID of the session, for example claude-opus-5-5")
    parser.add_argument("--effort", default="xhigh")
    parser.add_argument("--suite-id", required=True, help="name of this batch; reuse it to continue the batch")
    parser.add_argument("--cases-dir", type=Path, action="append", help="folder of case folders; repeat to merge several (default: the public cases)")
    parser.add_argument("--case", action="append", help="run only this case; repeat for several")
    parser.add_argument("--tier1-only", action="store_true", help="run only the cases marked for tier 1")
    parser.add_argument("--arms", default=f"{Arm.NO_SKILL.value},{Arm.NEW_SKILL.value}", help="comma-separated arms, run in this order")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--max-runs", type=int, default=40, help="stop when the batch holds this many runs")
    parser.add_argument("--max-cost-usd", type=float, default=40.0, help="stop when the batch has spent this much")
    parser.add_argument("--run-cost-limit-scale", type=float, default=1.0, help="multiply each case's dollar limit by this; the limits were set at Opus 5.5 list prices, so give about 2 for a model twice as dear")
    parser.add_argument("--run-time-limit-scale", type=float, default=1.0, help="multiply each case's time limit by this; the limits were set from Opus 5.5 runs, so give more for a slower model")
    parser.add_argument("--config-dir", type=Path, default=Path.home() / ".claude", help="the real configuration folder to snapshot")
    return parser.parse_args(arguments)


def select_cases(options: argparse.Namespace) -> tuple[EvalCase, ...]:
    cases: tuple[EvalCase, ...] = discover_cases(options.cases_dir or [PUBLIC_CASES_DIR])
    if options.tier1_only:
        cases = tuple(case for case in cases if case.in_tier1)
    if options.case:
        unknown: set[str] = set(options.case) - {case.name for case in cases}
        if unknown:
            raise SystemExit(f"unknown case names: {sorted(unknown)}")
        cases = tuple(case for case in cases if case.name in options.case)
    if not cases:
        raise SystemExit("no cases selected")
    return cases


def open_snapshot(store: RunStore, options: argparse.Namespace) -> ConfigSnapshot:
    """A continued batch keeps the snapshot it started with, even if the real configuration has changed since."""
    snapshots_root: Path = options.private_root / "config-snapshots"
    identity: SuiteIdentity | None = store.read_identity()
    if identity is not None:
        return open_config_snapshot(snapshots_root, identity.config_snapshot_id)
    return take_config_snapshot(options.config_dir, snapshots_root, SKILL_PACKAGE_DIR.name)


def main(arguments: list[str]) -> int:
    options: argparse.Namespace = parse_arguments(arguments)
    cases: tuple[EvalCase, ...] = select_cases(options)
    arms: tuple[Arm, ...] = tuple(Arm(name.strip()) for name in options.arms.split(","))

    options.private_root.mkdir(parents=True, exist_ok=True)
    free_bytes: int = shutil.disk_usage(options.private_root).free
    if free_bytes < MINIMUM_FREE_BYTES:
        raise SystemExit(f"only {free_bytes // 1024**3} GiB free under {options.private_root}; free some space first")

    harness: ClaudeCodeHarness = ClaudeCodeHarness(
        executable=options.claude_bin, token_file=options.token_file, model=options.model, effort=options.effort
    )
    harness.verify_version()

    store: RunStore = RunStore(options.private_root / "runs" / options.suite_id)
    snapshot: ConfigSnapshot = open_snapshot(store, options)
    store.bind_identity(
        SuiteIdentity(
            harness=HARNESS_NAME,
            harness_version=PINNED_VERSION,
            model=options.model,
            effort=options.effort,
            config_snapshot_id=snapshot.identifier,
            price_basis=PRICE_BASIS,
            permission_mode=PERMISSION_MODE,
            reads_user_configuration=True,
        )
    )
    plan: SuitePlan = SuitePlan(
        cases=cases,
        arms=arms,
        repeats=options.repeats,
        budget=SuiteBudget(
            max_runs=options.max_runs, max_cost_usd=options.max_cost_usd,
            run_cost_limit_scale=options.run_cost_limit_scale,
            run_time_limit_scale=options.run_time_limit_scale,
        ),
    )
    runner: SuiteRunner = SuiteRunner(
        harness=harness, store=store, snapshot=snapshot, skill_package_dir=SKILL_PACKAGE_DIR
    )
    stop_reason: StopReason = runner.run(plan)

    outcome_counts: Counter[str] = Counter(record.outcome.value for record in store.load_records())
    print(f"stopped: {stop_reason.value}")
    print(f"configuration snapshot: {snapshot.identifier}")
    print(f"runs so far: {dict(outcome_counts)}")
    return 0 if stop_reason is StopReason.FINISHED else EXIT_STOPPED_EARLY


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
