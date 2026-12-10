"""Check which requests make the agent load the evaluated skill.

Each request is sent to a headless session that has the skill installed; the session
is stopped as soon as the opening of its turn shows whether the skill was loaded.

Example:

  python3 run_trigger_eval.py --private-root <folder outside any repository> \\
      --claude-bin <pinned claude executable> --token-file <file with the login token> \\
      --model claude-opus-5-5 --run-id description-v1 --split train
"""

import argparse
import json
import sys
from pathlib import Path

from delegation_eval.arms import Arm
from delegation_eval.cases import NO_EXTRA_ENVIRONMENT, RunLimits
from delegation_eval.claude_code import ClaudeCodeHarness, RunRequest
from delegation_eval.config_snapshot import ConfigSnapshot, take_config_snapshot
from delegation_eval.headless_process import run_headless
from delegation_eval.trigger import (
    TriggerDecision,
    TriggerObserver,
    TriggerQuery,
    TriggerRun,
    TriggerScore,
    load_trigger_queries,
    score_trigger_runs,
    split_queries,
)
from delegation_eval.workspace import RunWorkspace, create_run_workspace, remove_run_workspace

SKILL_PACKAGE_DIR: Path = Path(__file__).resolve().parents[2]
DEFAULT_QUERIES_FILE: Path = Path(__file__).resolve().parents[1] / "trigger-eval.json"
# A trigger run only needs the opening of one turn: read-only tools, a few turns, a small budget.
TRIGGER_LIMITS: RunLimits = RunLimits(max_turns=4, timeout_seconds=180, max_cost_usd=1.0)
TRIGGER_ALLOWED_TOOLS: tuple[str, ...] = ("Skill", "Read", "Glob", "Grep")
STOP_GRACE_SECONDS: float = 5.0
EXIT_STOPPED_EARLY: int = 3


def parse_arguments(arguments: list[str]) -> argparse.Namespace:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--private-root", type=Path, required=True)
    parser.add_argument("--claude-bin", type=Path, required=True)
    parser.add_argument("--token-file", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--effort", default="xhigh")
    parser.add_argument("--run-id", required=True, help="name of this set of trigger runs; reuse it to continue")
    parser.add_argument("--queries", type=Path, default=DEFAULT_QUERIES_FILE)
    parser.add_argument("--split", choices=["all", "train", "validation"], default="all")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--max-runs", type=int, default=66)
    parser.add_argument("--config-dir", type=Path, default=Path.home() / ".claude")
    return parser.parse_args(arguments)


def select_queries(options: argparse.Namespace) -> tuple[TriggerQuery, ...]:
    queries: tuple[TriggerQuery, ...] = load_trigger_queries(options.queries)
    train, validation = split_queries(queries)
    return {"all": queries, "train": train, "validation": validation}[options.split]


def read_finished_runs(results_file: Path, queries: tuple[TriggerQuery, ...]) -> list[TriggerRun]:
    if not results_file.is_file():
        return []
    by_text: dict[str, TriggerQuery] = {query.text: query for query in queries}
    runs: list[TriggerRun] = []
    with results_file.open(encoding="utf-8") as lines:
        for line in lines:
            entry: dict[str, object] = json.loads(line)
            query: TriggerQuery | None = by_text.get(str(entry["query"]))
            if query is not None:
                decision: object = entry["decision"]
                runs.append(
                    TriggerRun(
                        query=query,
                        repeat=int(str(entry["repeat"])),
                        decision=TriggerDecision(decision) if isinstance(decision, str) else None,
                    )
                )
    return runs


def run_one(
    query: TriggerQuery, repeat: int, run_dir: Path, harness: ClaudeCodeHarness, snapshot: ConfigSnapshot, sequence: int
) -> TriggerRun:
    workspace: RunWorkspace = create_run_workspace(
        root=run_dir / "work" / f"run-{sequence}",
        files_dir=None,
        fixture_skills=(),
        snapshot=snapshot,
        skill_package_dir=SKILL_PACKAGE_DIR,
        prior_conversation=None,
    )
    try:
        observer: TriggerObserver = TriggerObserver(SKILL_PACKAGE_DIR.name)
        transcripts_dir: Path = run_dir / "transcripts"
        transcripts_dir.mkdir(parents=True, exist_ok=True)
        run_headless(
            command=harness.command(
                RunRequest(prompt=query.text, limits=TRIGGER_LIMITS, allowed_tools=TRIGGER_ALLOWED_TOOLS, arm=Arm.NEW_SKILL)
            ),
            environment=harness.environment(workspace, NO_EXTRA_ENVIRONMENT),
            working_dir=workspace.tree_dir,
            transcript_file=transcripts_dir / f"run-{sequence}.jsonl",
            stderr_file=transcripts_dir / f"run-{sequence}.stderr.txt",
            timeout_seconds=TRIGGER_LIMITS.timeout_seconds,
            should_stop=observer.observe,
            interrupt_grace_seconds=STOP_GRACE_SECONDS,
        )
        return TriggerRun(query=query, repeat=repeat, decision=observer.decision)
    finally:
        remove_run_workspace(workspace)


def print_score(score: TriggerScore) -> None:
    print(f"queries right: {score.correct_queries}/{score.queries}")
    print(f"false-trigger rate (loaded on requests that should not): {_percent(score.false_trigger_rate)}")
    print(f"missed-trigger rate (not loaded on requests that should): {_percent(score.missed_trigger_rate)}")
    for kind_score in score.by_kind:
        print(
            f"  {kind_score.kind}: {kind_score.correct_queries}/{kind_score.queries} queries right, "
            f"{kind_score.triggered_runs}/{kind_score.decided_runs} runs loaded the skill, "
            f"{kind_score.undecided_runs} undecided"
        )
    for query_text in score.wrong_queries:
        print(f"  wrong: {query_text[:80]}")


def _percent(rate: float | None) -> str:
    return "n/a" if rate is None else f"{rate:.0%}"


def main(arguments: list[str]) -> int:
    options: argparse.Namespace = parse_arguments(arguments)
    queries: tuple[TriggerQuery, ...] = select_queries(options)
    harness: ClaudeCodeHarness = ClaudeCodeHarness(
        executable=options.claude_bin, token_file=options.token_file, model=options.model, effort=options.effort
    )
    harness.verify_version()
    run_dir: Path = options.private_root / "trigger-runs" / options.run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    snapshot: ConfigSnapshot = take_config_snapshot(
        options.config_dir, options.private_root / "config-snapshots", SKILL_PACKAGE_DIR.name
    )
    results_file: Path = run_dir / "results.jsonl"
    runs: list[TriggerRun] = read_finished_runs(results_file, queries)
    finished: set[tuple[str, int]] = {(run.query.text, run.repeat) for run in runs}
    stopped_early: bool = False
    for repeat in range(1, options.repeats + 1):
        for query in queries:
            if (query.text, repeat) in finished:
                continue
            if len(runs) >= options.max_runs:
                stopped_early = True
                break
            run: TriggerRun = run_one(query, repeat, run_dir, harness, snapshot, sequence=len(runs) + 1)
            runs.append(run)
            with results_file.open("a", encoding="utf-8") as results:
                entry: dict[str, object] = {
                    "query": query.text,
                    "kind": query.kind,
                    "repeat": repeat,
                    "decision": run.decision.value if run.decision is not None else None,
                }
                results.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"configuration snapshot: {snapshot.identifier}")
    print_score(score_trigger_runs(runs))
    return EXIT_STOPPED_EARLY if stopped_early else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
