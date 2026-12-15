"""Compares arms of a batch: pass-rate regressions, cost per pass, and what delegation cost or saved.

Costs are compared only between arms of the same batch identity (same harness version,
model, price basis, and configuration snapshot). Judgments use per-case medians over the
repeats; intervals come from a paired bootstrap that resamples cases, keeping each case's
two arms together.
"""

import math
import random
import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from delegation_eval.arms import Arm
from delegation_eval.cases import CaseKind, DelegationExpectation
from delegation_eval.cost_split import UnsplitCause, subagent_share_usd
from delegation_eval.run_records import RunOutcome, RunRecord
from delegation_eval.transcript import is_same_model

BOOTSTRAP_RESAMPLES: int = 10_000
BOOTSTRAP_SEED: int = 20261209
INTERVAL_LOW_FRACTION: float = 0.025
INTERVAL_HIGH_FRACTION: float = 0.975
COST_REDUCTION_TARGET: float = -0.15
ALLOWED_NET_REGRESSED_CASES: int = 1
WORSENING_REVIEW_THRESHOLD: float = 0.05
HEADROOM_SPAWN_SHARE_FLOOR: float = 0.10
HEADROOM_SUBAGENT_COST_SHARE_FLOOR: float = 0.15
LIST_PRICE_BASIS: str = "list"
CONSECUTIVE_PASS_COUNT: int = 3


def final_records(records: Sequence[RunRecord]) -> list[RunRecord]:
    """One record per run: the latest one that says something about the agent."""
    latest: dict[tuple[str, Arm, int], RunRecord] = {}
    for record in records:
        if record.outcome.is_final:
            latest[(record.key.case, record.key.arm, record.key.repeat)] = record
    return list(latest.values())


@dataclass(frozen=True)
class Distribution:
    count: int
    mean: float
    median: float
    p90: float
    maximum: float


def describe(values: Sequence[float]) -> Distribution | None:
    if not values:
        return None
    ordered: list[float] = sorted(values)
    return Distribution(
        count=len(ordered),
        mean=statistics.fmean(ordered),
        median=statistics.median(ordered),
        p90=_percentile(ordered, 0.9),
        maximum=ordered[-1],
    )


@dataclass(frozen=True)
class CaseArmSummary:
    case: str
    arm: Arm
    kind: CaseKind
    expectation: DelegationExpectation
    runs: int
    passes: int
    limit_reached: int
    passed_first_repeats: bool
    median_cost_usd: float | None
    median_duration_seconds: float
    median_parent_context_peak_tokens: float
    runs_with_spawn: int
    median_spawn_count: float

    @property
    def pass_rate(self) -> float:
        return self.passes / self.runs


def summarize(records: Sequence[RunRecord]) -> dict[tuple[str, Arm], CaseArmSummary]:
    grouped: dict[tuple[str, Arm], list[RunRecord]] = {}
    for record in final_records(records):
        grouped.setdefault((record.key.case, record.key.arm), []).append(record)
    return {group_key: _summarize_group(group) for group_key, group in grouped.items()}


def _summarize_group(group: Sequence[RunRecord]) -> CaseArmSummary:
    first: RunRecord = group[0]
    costs: list[float] = [record.cost_usd for record in group if record.cost_usd is not None]
    first_repeats: list[RunRecord] = [record for record in group if record.key.repeat <= CONSECUTIVE_PASS_COUNT]
    return CaseArmSummary(
        case=first.key.case,
        arm=first.key.arm,
        kind=first.case_kind,
        expectation=first.delegation_expectation,
        runs=len(group),
        passes=sum(1 for record in group if record.outcome is RunOutcome.PASSED),
        limit_reached=sum(1 for record in group if record.outcome is RunOutcome.LIMIT_REACHED),
        passed_first_repeats=len(first_repeats) == CONSECUTIVE_PASS_COUNT
        and all(record.outcome is RunOutcome.PASSED for record in first_repeats),
        median_cost_usd=statistics.median(costs) if costs else None,
        median_duration_seconds=statistics.median(record.duration_seconds for record in group),
        median_parent_context_peak_tokens=statistics.median(record.parent_context_peak_tokens for record in group),
        runs_with_spawn=sum(1 for record in group if record.spawn_count > 0),
        median_spawn_count=statistics.median(record.spawn_count for record in group),
    )


@dataclass(frozen=True)
class CasePair:
    baseline: CaseArmSummary
    candidate: CaseArmSummary


def pair_cases(
    summaries: dict[tuple[str, Arm], CaseArmSummary], baseline: Arm, candidate: Arm
) -> list[CasePair]:
    """Cases that have final runs in both arms, in name order."""
    cases: list[str] = sorted({case for case, arm in summaries if arm is baseline} & {case for case, arm in summaries if arm is candidate})
    return [CasePair(baseline=summaries[(case, baseline)], candidate=summaries[(case, candidate)]) for case in cases]


@dataclass(frozen=True)
class PassRateComparison:
    regressed_cases: tuple[str, ...]
    improved_cases: tuple[str, ...]
    critical_regressions: tuple[str, ...]
    cases_to_review: tuple[str, ...]

    @property
    def net_regressed_count(self) -> int:
        return len(self.regressed_cases) - len(self.improved_cases)

    @property
    def within_guard(self) -> bool:
        """The regression guard: at most one case net worse, and no task that should stay direct got worse."""
        return self.net_regressed_count <= ALLOWED_NET_REGRESSED_CASES and not self.critical_regressions


def compare_pass_rates(pairs: Sequence[CasePair]) -> PassRateComparison:
    regressed: list[str] = [pair.baseline.case for pair in pairs if pair.candidate.pass_rate < pair.baseline.pass_rate]
    improved: list[str] = [pair.baseline.case for pair in pairs if pair.candidate.pass_rate > pair.baseline.pass_rate]
    critical: list[str] = [
        pair.baseline.case
        for pair in pairs
        if pair.candidate.pass_rate < pair.baseline.pass_rate and pair.baseline.expectation is DelegationExpectation.DIRECT
    ]
    to_review: list[str] = [
        pair.baseline.case for pair in pairs if pair.baseline.passes > 0 and pair.candidate.passes < pair.candidate.runs
    ]
    return PassRateComparison(
        regressed_cases=tuple(regressed),
        improved_cases=tuple(improved),
        critical_regressions=tuple(critical),
        cases_to_review=tuple(to_review),
    )


@dataclass(frozen=True)
class RelativeChange:
    """Candidate against baseline as a fraction: -0.15 is a 15% drop."""

    baseline_value: float
    candidate_value: float
    change: float
    interval_low: float
    interval_high: float

    @property
    def meets_cost_reduction_target(self) -> bool:
        return self.change <= COST_REDUCTION_TARGET and self.interval_high < 0

    @property
    def needs_review_as_worse(self) -> bool:
        """Not an automatic failure: the point at which the transcripts are opened."""
        return self.change > WORSENING_REVIEW_THRESHOLD or self.interval_low > 0


def compare_cost_per_pass(pairs: Sequence[CasePair], resamples: int = BOOTSTRAP_RESAMPLES) -> RelativeChange | None:
    """Cost per pass is the cost of one pass through the cases over the passes it is expected to yield."""
    priced: list[CasePair] = [
        pair for pair in pairs if pair.baseline.median_cost_usd is not None and pair.candidate.median_cost_usd is not None
    ]
    return _compare(priced, _cost_per_pass_of_baseline, _cost_per_pass_of_candidate, resamples)


def compare_duration(pairs: Sequence[CasePair]) -> RelativeChange | None:
    return _compare(
        pairs,
        lambda sample: sum(pair.baseline.median_duration_seconds for pair in sample),
        lambda sample: sum(pair.candidate.median_duration_seconds for pair in sample),
    )


def compare_parent_context_peak(pairs: Sequence[CasePair]) -> RelativeChange | None:
    return _compare(
        pairs,
        lambda sample: sum(pair.baseline.median_parent_context_peak_tokens for pair in sample),
        lambda sample: sum(pair.candidate.median_parent_context_peak_tokens for pair in sample),
    )


def compare_cost(pairs: Sequence[CasePair]) -> RelativeChange | None:
    priced: list[CasePair] = [
        pair for pair in pairs if pair.baseline.median_cost_usd is not None and pair.candidate.median_cost_usd is not None
    ]
    return _compare(
        priced,
        lambda sample: sum(pair.baseline.median_cost_usd or 0.0 for pair in sample),
        lambda sample: sum(pair.candidate.median_cost_usd or 0.0 for pair in sample),
    )


def _cost_per_pass_of_baseline(sample: Sequence[CasePair]) -> float | None:
    expected_passes: float = sum(pair.baseline.pass_rate for pair in sample)
    if expected_passes == 0:
        return None
    return sum(pair.baseline.median_cost_usd or 0.0 for pair in sample) / expected_passes


def _cost_per_pass_of_candidate(sample: Sequence[CasePair]) -> float | None:
    expected_passes: float = sum(pair.candidate.pass_rate for pair in sample)
    if expected_passes == 0:
        return None
    return sum(pair.candidate.median_cost_usd or 0.0 for pair in sample) / expected_passes


def _compare(
    pairs: Sequence[CasePair],
    baseline_value: Callable[[Sequence[CasePair]], float | None],
    candidate_value: Callable[[Sequence[CasePair]], float | None],
    resamples: int = BOOTSTRAP_RESAMPLES,
) -> RelativeChange | None:
    """Point estimate on all pairs, interval from resampling the pairs with replacement."""
    point: tuple[float, float, float] | None = _relative_change(pairs, baseline_value, candidate_value)
    if point is None:
        return None
    generator: random.Random = random.Random(BOOTSTRAP_SEED)
    resampled_changes: list[float] = []
    for _ in range(resamples):
        sample: list[CasePair] = generator.choices(pairs, k=len(pairs))
        resampled: tuple[float, float, float] | None = _relative_change(sample, baseline_value, candidate_value)
        if resampled is not None:
            resampled_changes.append(resampled[2])
    resampled_changes.sort()
    return RelativeChange(
        baseline_value=point[0],
        candidate_value=point[1],
        change=point[2],
        interval_low=_percentile(resampled_changes, INTERVAL_LOW_FRACTION),
        interval_high=_percentile(resampled_changes, INTERVAL_HIGH_FRACTION),
    )


def _relative_change(
    pairs: Sequence[CasePair],
    baseline_value: Callable[[Sequence[CasePair]], float | None],
    candidate_value: Callable[[Sequence[CasePair]], float | None],
) -> tuple[float, float, float] | None:
    if not pairs:
        return None
    baseline: float | None = baseline_value(pairs)
    candidate: float | None = candidate_value(pairs)
    if baseline is None or candidate is None or baseline == 0:
        return None
    return baseline, candidate, candidate / baseline - 1


@dataclass(frozen=True)
class DelegationConfusion:
    """How the decision to delegate lined up with whether delegating was worth it, counted in runs."""

    worthwhile_delegated: int
    worthwhile_not_delegated: int
    direct_delegated: int
    direct_not_delegated: int

    @property
    def unnecessary_delegation_rate(self) -> float | None:
        direct_runs: int = self.direct_delegated + self.direct_not_delegated
        return self.direct_delegated / direct_runs if direct_runs else None


def delegation_confusion(records: Sequence[RunRecord], arm: Arm) -> DelegationConfusion:
    arm_records: list[RunRecord] = [record for record in final_records(records) if record.key.arm is arm]

    def count(expectation: DelegationExpectation, delegated: bool) -> int:
        return sum(
            1
            for record in arm_records
            if record.delegation_expectation is expectation and (record.spawn_count > 0) == delegated
        )

    return DelegationConfusion(
        worthwhile_delegated=count(DelegationExpectation.WORTHWHILE, True),
        worthwhile_not_delegated=count(DelegationExpectation.WORTHWHILE, False),
        direct_delegated=count(DelegationExpectation.DIRECT, True),
        direct_not_delegated=count(DelegationExpectation.DIRECT, False),
    )


@dataclass(frozen=True)
class Headroom:
    """Whether the baseline wastes enough on delegation for a 15% cost drop to be reachable at all."""

    direct_runs: int
    direct_runs_with_spawn: int
    baseline_cost_usd: float
    known_subagent_cost_usd: float
    unsplit_runs_by_cause: dict[UnsplitCause, int]

    @property
    def runs_with_unsplit_cost(self) -> int:
        return sum(self.unsplit_runs_by_cause.values())

    @property
    def spawn_share(self) -> float | None:
        return self.direct_runs_with_spawn / self.direct_runs if self.direct_runs else None

    @property
    def known_subagent_cost_share(self) -> float | None:
        """A lower bound when some runs could not be split between parent and subagents."""
        return self.known_subagent_cost_usd / self.baseline_cost_usd if self.baseline_cost_usd else None

    @property
    def has_room_to_save(self) -> bool | None:
        """None when the split is incomplete and the known part does not settle it."""
        spawn_share: float | None = self.spawn_share
        cost_share: float | None = self.known_subagent_cost_share
        if spawn_share is None or cost_share is None:
            return None
        if spawn_share >= HEADROOM_SPAWN_SHARE_FLOOR or cost_share >= HEADROOM_SUBAGENT_COST_SHARE_FLOOR:
            return True
        return None if self.runs_with_unsplit_cost else False


def measure_headroom(records: Sequence[RunRecord], baseline: Arm) -> Headroom:
    baseline_records: list[RunRecord] = [record for record in final_records(records) if record.key.arm is baseline]
    direct_records: list[RunRecord] = [
        record for record in baseline_records if record.delegation_expectation is DelegationExpectation.DIRECT
    ]
    subagent_costs: list[float | UnsplitCause] = [subagent_cost_usd(record) for record in baseline_records]
    unsplit_causes: list[UnsplitCause] = [cost for cost in subagent_costs if isinstance(cost, UnsplitCause)]
    return Headroom(
        direct_runs=len(direct_records),
        direct_runs_with_spawn=sum(1 for record in direct_records if record.spawn_count > 0),
        baseline_cost_usd=sum(record.cost_usd or 0.0 for record in baseline_records),
        known_subagent_cost_usd=sum(cost for cost in subagent_costs if not isinstance(cost, UnsplitCause)),
        unsplit_runs_by_cause={cause: unsplit_causes.count(cause) for cause in UnsplitCause if cause in unsplit_causes},
    )


def subagent_cost_usd(record: RunRecord) -> float | UnsplitCause:
    """What the run's subagents cost, or why it cannot be told.

    The harness reports cost per model, not per agent. A model only subagents ran on is
    theirs entirely; the session model, when subagents ran on it too, is split by
    `subagent_share_usd`.
    """
    if record.spawn_count + record.nested_spawn_count == 0:
        return 0.0
    if record.session_model is None or not record.subagent_models:
        return UnsplitCause.SUBAGENT_MODEL_NOT_OBSERVED
    subagent_cost: float = 0.0
    for spend in record.spend_by_model:
        if not any(is_same_model(spend.model, model) for model in record.subagent_models):
            continue
        if not is_same_model(spend.model, record.session_model):
            subagent_cost += spend.cost_usd
            continue
        shared_model_part: float | UnsplitCause = subagent_share_usd(spend)
        if isinstance(shared_model_part, UnsplitCause):
            return shared_model_part
        subagent_cost += shared_model_part
    return subagent_cost


def parent_model_cost_share(records: Sequence[RunRecord], arm: Arm) -> float | None:
    """The share of an arm's cost spent on the session's own model."""
    arm_records: list[RunRecord] = [record for record in final_records(records) if record.key.arm is arm]
    total_cost: float = sum(spend.cost_usd for record in arm_records for spend in record.spend_by_model)
    if total_cost == 0:
        return None
    parent_cost: float = sum(
        spend.cost_usd
        for record in arm_records
        if record.session_model is not None
        for spend in record.spend_by_model
        if is_same_model(spend.model, record.session_model)
    )
    return parent_cost / total_cost


def runs_priced_off_list(records: Sequence[RunRecord]) -> list[str]:
    """Runs whose cost was not computed at list price and so must not enter a cost judgment."""
    return [
        record.key.run_id
        for record in final_records(records)
        if any(spend.cost_basis not in (None, LIST_PRICE_BASIS) for spend in record.spend_by_model)
    ]


def consecutive_pass_rate(summaries: Sequence[CaseArmSummary]) -> float | None:
    """Share of cases that passed each of their first three repeats, among cases that have three."""
    eligible: list[CaseArmSummary] = [summary for summary in summaries if summary.runs >= CONSECUTIVE_PASS_COUNT]
    if not eligible:
        return None
    return sum(1 for summary in eligible if summary.passed_first_repeats) / len(eligible)


def _percentile(ordered: Sequence[float], fraction: float) -> float:
    """Linear interpolation between the two nearest ranks of an ascending sequence."""
    if not ordered:
        return math.nan
    position: float = fraction * (len(ordered) - 1)
    lower: int = math.floor(position)
    upper: int = math.ceil(position)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)
