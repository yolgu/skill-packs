"""How many repeats per case the second-stage evaluation needs, judged from the measured baseline.

The evaluation has enough power at a repeat count when, if the candidate's true cost per pass
were 15% below the baseline's, the cost-per-pass comparison would put the upper bound of its
95% interval below 0 in at least 80% of evaluations.

Simulation model: one simulated evaluation at r repeats draws, for every case, r baseline runs
with replacement from that case's measured baseline runs, and r candidate runs drawn the same way
with their cost multiplied by 0.85 (pass or fail kept as drawn). The two simulated arms go through
the same summary, pairing and `compare_cost_per_pass` as a real evaluation, so failed and unpriced
runs are treated exactly as they are there. Power is the share of simulated evaluations whose
interval's upper bound is below 0.

Limitation: each case's runs are drawn from the few runs actually measured (usually three), which
understate the case's true run-to-run spread, so the estimated power is optimistic.
"""

import dataclasses
import random
from collections.abc import Sequence
from dataclasses import dataclass

from delegation_eval.arms import Arm
from delegation_eval.run_records import RunKey, RunRecord
from delegation_eval.statistics import (
    COST_REDUCTION_TARGET,
    CasePair,
    RelativeChange,
    compare_cost_per_pass,
    final_records,
    pair_cases,
    summarize,
)

MAXIMUM_REPEATS: int = 5
REQUIRED_POWER: float = 0.80
MINIMUM_MEASURED_REPEATS: int = 2
SIMULATED_EVALUATIONS: int = 1_000
# Each simulated evaluation runs its own bootstrap; 2,000 resamples keep the 97.5th percentile
# stable while letting a thousand evaluations per repeat count finish in well under a minute.
SIMULATION_BOOTSTRAP_RESAMPLES: int = 2_000
SIMULATION_SEED: int = 20261210
TRUE_CANDIDATE_COST_FACTOR: float = 1 + COST_REDUCTION_TARGET
SIMULATED_BASELINE: Arm = Arm.NO_SKILL
SIMULATED_CANDIDATE: Arm = Arm.NEW_SKILL


class RepeatPlanUnavailable(Exception):
    """The baseline cannot show how much the runs of a case vary, so no repeat count can be estimated."""


@dataclass(frozen=True)
class RepeatPower:
    repeats: int
    power: float


@dataclass(frozen=True)
class RepeatPlan:
    measured_repeats: int
    powers: tuple[RepeatPower, ...]

    @property
    def sufficient_repeats(self) -> int | None:
        """The smallest repeat count that reaches the required power; None means the evaluation lacks power."""
        return next((power.repeats for power in self.powers if power.power >= REQUIRED_POWER), None)


def plan_repeats(records: Sequence[RunRecord], baseline: Arm, simulations: int = SIMULATED_EVALUATIONS) -> RepeatPlan:
    runs_by_case: dict[str, list[RunRecord]] = _baseline_runs_by_case(records, baseline)
    measured_repeats: int = min(len(runs) for runs in runs_by_case.values())
    if _cost_per_pass_change(_measured_evaluation(runs_by_case)) is None:
        raise RepeatPlanUnavailable(
            f"arm {baseline.value} has no baseline pass with a known cost, so cost per pass is undefined"
        )
    repeat_counts: range = range(measured_repeats, max(measured_repeats, MAXIMUM_REPEATS) + 1)
    return RepeatPlan(
        measured_repeats=measured_repeats,
        powers=tuple(_estimate_power(runs_by_case, repeats, simulations) for repeats in repeat_counts),
    )


def _baseline_runs_by_case(records: Sequence[RunRecord], baseline: Arm) -> dict[str, list[RunRecord]]:
    runs_by_case: dict[str, list[RunRecord]] = {}
    for record in final_records(records):
        if record.key.arm is baseline:
            runs_by_case.setdefault(record.key.case, []).append(record)
    if not runs_by_case:
        raise RepeatPlanUnavailable(f"arm {baseline.value} has no final runs")
    thin_cases: list[str] = sorted(case for case, runs in runs_by_case.items() if len(runs) < MINIMUM_MEASURED_REPEATS)
    if thin_cases:
        raise RepeatPlanUnavailable(
            f"{len(thin_cases)} of {len(runs_by_case)} cases have fewer than {MINIMUM_MEASURED_REPEATS} final runs"
            f" of arm {baseline.value}, so their run-to-run spread is unknown: {', '.join(thin_cases)}"
        )
    return {case: sorted(runs_by_case[case], key=lambda run: run.key.repeat) for case in sorted(runs_by_case)}


def _estimate_power(runs_by_case: dict[str, list[RunRecord]], repeats: int, simulations: int) -> RepeatPower:
    detected: int = 0
    for simulation in range(simulations):
        # One generator per simulated evaluation, so a case that adds nothing to the comparison
        # (sorted after the others) leaves every other draw unchanged.
        generator: random.Random = random.Random(f"{SIMULATION_SEED}:{repeats}:{simulation}")
        change: RelativeChange | None = _cost_per_pass_change(_simulated_evaluation(runs_by_case, repeats, generator))
        if change is not None and change.interval_high < 0:
            detected += 1
    return RepeatPower(repeats=repeats, power=detected / simulations)


def _measured_evaluation(runs_by_case: dict[str, list[RunRecord]]) -> list[RunRecord]:
    """The measured runs themselves as the baseline, and the same runs 15% cheaper as the candidate."""
    return [
        _as_simulated_run(run, arm, cost_factor, run.key.repeat)
        for runs in runs_by_case.values()
        for run in runs
        for arm, cost_factor in ((SIMULATED_BASELINE, 1.0), (SIMULATED_CANDIDATE, TRUE_CANDIDATE_COST_FACTOR))
    ]


def _simulated_evaluation(
    runs_by_case: dict[str, list[RunRecord]], repeats: int, generator: random.Random
) -> list[RunRecord]:
    simulated_runs: list[RunRecord] = []
    for runs in runs_by_case.values():
        for arm, cost_factor in ((SIMULATED_BASELINE, 1.0), (SIMULATED_CANDIDATE, TRUE_CANDIDATE_COST_FACTOR)):
            drawn_runs: list[RunRecord] = generator.choices(runs, k=repeats)
            simulated_runs += [
                _as_simulated_run(run, arm, cost_factor, repeat) for repeat, run in enumerate(drawn_runs, start=1)
            ]
    return simulated_runs


def _as_simulated_run(run: RunRecord, arm: Arm, cost_factor: float, repeat: int) -> RunRecord:
    cost_usd: float | None = None if run.cost_usd is None else run.cost_usd * cost_factor
    return dataclasses.replace(run, key=RunKey(case=run.key.case, arm=arm, repeat=repeat), cost_usd=cost_usd)


def _cost_per_pass_change(simulated_runs: Sequence[RunRecord]) -> RelativeChange | None:
    pairs: list[CasePair] = pair_cases(summarize(simulated_runs), SIMULATED_BASELINE, SIMULATED_CANDIDATE)
    return compare_cost_per_pass(pairs, SIMULATION_BOOTSTRAP_RESAMPLES)
