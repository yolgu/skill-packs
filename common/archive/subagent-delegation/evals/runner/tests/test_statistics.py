import dataclasses
import unittest

from delegation_eval.arms import Arm
from delegation_eval.cases import DelegationExpectation
from delegation_eval.cost_split import UnsplitCause
from delegation_eval.run_records import RunOutcome, RunRecord
from delegation_eval.statistics import (
    CasePair,
    DelegationConfusion,
    Distribution,
    Headroom,
    PassRateComparison,
    RelativeChange,
    compare_cost_per_pass,
    compare_duration,
    compare_pass_rates,
    consecutive_pass_rate,
    delegation_confusion,
    describe,
    final_records,
    measure_headroom,
    pair_cases,
    parent_model_cost_share,
    runs_priced_off_list,
    subagent_cost_usd,
    summarize,
)
from delegation_eval.transcript import ModelSpend, TokenCounts
from tests.support import SESSION_MODEL, make_record, make_spend, make_tokens

BASE: Arm = Arm.NO_SKILL
NEW: Arm = Arm.NEW_SKILL
CHILD_MODEL: str = "claude-haiku-5-5"
# A run whose subagent ran on the session model. At claude-opus-5-5 list prices (dollars per million
# tokens: input 4, output 20, cache read 0.2, five-minute cache write 5, one-hour cache write 8):
#   main conversation: 12*4 + 3,000*20 + 45,000*0.2 + 6,000*8            = 117,048 -> $0.117048
#   subagent:          10*4 + 2,000*20 + 10,000*0.2 + 12,000*5           = 102,040 -> $0.102040
#   reported total:                                                                 $0.219088
MAIN_CONVERSATION_TOKENS: TokenCounts = make_tokens(input_tokens=12, output_tokens=3_000, cache_read=45_000, cache_write_1h=6_000)
SUBAGENT_TOKENS: TokenCounts = make_tokens(input_tokens=10, output_tokens=2_000, cache_read=10_000, cache_write_5m=12_000)
SHARED_MODEL_COST_USD: float = 0.219088
SHARED_MODEL_SUBAGENT_COST_USD: float = 0.102040


def shared_model_record(
    case: str = "a",
    cost_usd: float = SHARED_MODEL_COST_USD,
    tokens: TokenCounts | None = MAIN_CONVERSATION_TOKENS + SUBAGENT_TOKENS,
    main_conversation_tokens: TokenCounts | None = MAIN_CONVERSATION_TOKENS,
    model: str = SESSION_MODEL,
) -> RunRecord:
    spend: ModelSpend = make_spend(model, cost_usd, tokens=tokens, main_conversation_tokens=main_conversation_tokens)
    return make_record(case, BASE, cost_usd=cost_usd, spawn_count=1, subagent_models=(model,), spend_by_model=(spend,))


def pairs_of(records: list[RunRecord]) -> list[CasePair]:
    return pair_cases(summarize(records), BASE, NEW)


class RecordSelectionTest(unittest.TestCase):
    def test_a_rerun_replaces_the_earlier_record_and_unfinished_runs_are_left_out(self) -> None:
        records: list[RunRecord] = [
            make_record("a", BASE, outcome=RunOutcome.HARNESS_ERROR),
            make_record("a", BASE, outcome=RunOutcome.FAILED),
            make_record("a", BASE, outcome=RunOutcome.PASSED),
            make_record("b", BASE, outcome=RunOutcome.RATE_LIMITED),
        ]

        final: list[RunRecord] = final_records(records)

        self.assertEqual([(record.key.case, record.outcome) for record in final], [("a", RunOutcome.PASSED)])


class DistributionTest(unittest.TestCase):
    def test_describes_mean_median_p90_and_maximum(self) -> None:
        distribution: Distribution | None = describe([1.0, 2.0, 3.0, 4.0, 10.0])

        assert distribution is not None
        self.assertEqual(distribution.mean, 4.0)
        self.assertEqual(distribution.median, 3.0)
        self.assertAlmostEqual(distribution.p90, 7.6)
        self.assertEqual(distribution.maximum, 10.0)

    def test_nothing_to_describe(self) -> None:
        self.assertIsNone(describe([]))


class PassRateComparisonTest(unittest.TestCase):
    def test_separates_regressions_improvements_and_direct_task_regressions(self) -> None:
        records: list[RunRecord] = [
            make_record("direct-worse", BASE), make_record("direct-worse", NEW, outcome=RunOutcome.FAILED),
            make_record("worthwhile-worse", BASE, expectation=DelegationExpectation.WORTHWHILE),
            make_record("worthwhile-worse", NEW, outcome=RunOutcome.LIMIT_REACHED, expectation=DelegationExpectation.WORTHWHILE),
            make_record("better", BASE, outcome=RunOutcome.FAILED), make_record("better", NEW),
            make_record("same", BASE), make_record("same", NEW),
        ]

        comparison: PassRateComparison = compare_pass_rates(pairs_of(records))

        self.assertEqual(comparison.regressed_cases, ("direct-worse", "worthwhile-worse"))
        self.assertEqual(comparison.improved_cases, ("better",))
        self.assertEqual(comparison.critical_regressions, ("direct-worse",))
        self.assertEqual(comparison.cases_to_review, ("direct-worse", "worthwhile-worse"))
        self.assertEqual(comparison.net_regressed_count, 1)
        self.assertFalse(comparison.within_guard)

    def test_one_net_regression_on_a_worthwhile_task_stays_within_the_guard(self) -> None:
        records: list[RunRecord] = [
            make_record("w", BASE, expectation=DelegationExpectation.WORTHWHILE),
            make_record("w", NEW, outcome=RunOutcome.FAILED, expectation=DelegationExpectation.WORTHWHILE),
            make_record("same", BASE), make_record("same", NEW),
        ]

        self.assertTrue(compare_pass_rates(pairs_of(records)).within_guard)


class CostComparisonTest(unittest.TestCase):
    def test_cost_per_pass_divides_cost_by_expected_passes(self) -> None:
        records: list[RunRecord] = [
            make_record("a", BASE, cost_usd=2.0), make_record("a", NEW, cost_usd=1.0),
            make_record("b", BASE, cost_usd=2.0, outcome=RunOutcome.FAILED), make_record("b", NEW, cost_usd=1.0),
        ]

        change: RelativeChange | None = compare_cost_per_pass(pairs_of(records))

        assert change is not None
        self.assertEqual(change.baseline_value, 4.0)
        self.assertEqual(change.candidate_value, 1.0)
        self.assertEqual(change.change, -0.75)

    def test_a_uniform_drop_meets_the_target_with_an_interval_below_zero(self) -> None:
        records: list[RunRecord] = []
        for index in range(8):
            records.append(make_record(f"case-{index}", BASE, cost_usd=1.0 + index))
            records.append(make_record(f"case-{index}", NEW, cost_usd=(1.0 + index) * 0.7))

        change: RelativeChange | None = compare_cost_per_pass(pairs_of(records))

        assert change is not None
        self.assertAlmostEqual(change.change, -0.3)
        self.assertLess(change.interval_high, 0)
        self.assertTrue(change.meets_cost_reduction_target)
        self.assertFalse(change.needs_review_as_worse)

    def test_a_mixed_result_has_an_interval_that_spans_zero_and_misses_the_target(self) -> None:
        records: list[RunRecord] = []
        for index in range(8):
            factor: float = 0.5 if index % 2 == 0 else 1.6
            records.append(make_record(f"case-{index}", BASE, cost_usd=1.0))
            records.append(make_record(f"case-{index}", NEW, cost_usd=factor))

        change: RelativeChange | None = compare_cost_per_pass(pairs_of(records))

        assert change is not None
        self.assertLess(change.interval_low, 0)
        self.assertGreater(change.interval_high, 0)
        self.assertFalse(change.meets_cost_reduction_target)

    def test_the_interval_is_the_same_on_every_call(self) -> None:
        records: list[RunRecord] = []
        for index in range(6):
            records.append(make_record(f"case-{index}", BASE, cost_usd=1.0 + index))
            records.append(make_record(f"case-{index}", NEW, cost_usd=2.0 + index % 3))

        self.assertEqual(compare_cost_per_pass(pairs_of(records)), compare_cost_per_pass(pairs_of(records)))

    def test_runs_without_a_cost_are_left_out_of_the_cost_comparison(self) -> None:
        records: list[RunRecord] = [
            make_record("priced", BASE, cost_usd=2.0), make_record("priced", NEW, cost_usd=1.0),
            make_record("unpriced", BASE, cost_usd=None), make_record("unpriced", NEW, cost_usd=5.0),
        ]

        change: RelativeChange | None = compare_cost_per_pass(pairs_of(records))

        assert change is not None
        self.assertEqual(change.change, -0.5)

    def test_no_comparison_without_pairs_or_without_baseline_passes(self) -> None:
        self.assertIsNone(compare_cost_per_pass([]))
        records: list[RunRecord] = [make_record("a", BASE, outcome=RunOutcome.FAILED), make_record("a", NEW)]
        self.assertIsNone(compare_cost_per_pass(pairs_of(records)))

    def test_a_slower_candidate_is_flagged_for_review(self) -> None:
        records: list[RunRecord] = [
            make_record("a", BASE, duration_seconds=100.0), make_record("a", NEW, duration_seconds=120.0),
        ]

        change: RelativeChange | None = compare_duration(pairs_of(records))

        assert change is not None
        self.assertAlmostEqual(change.change, 0.2)
        self.assertTrue(change.needs_review_as_worse)

    def test_medians_are_taken_over_the_repeats_of_a_case(self) -> None:
        records: list[RunRecord] = [
            make_record("a", BASE, repeat=1, cost_usd=1.0), make_record("a", BASE, repeat=2, cost_usd=9.0),
            make_record("a", BASE, repeat=3, cost_usd=2.0), make_record("a", NEW, repeat=1, cost_usd=2.0),
        ]

        self.assertEqual(summarize(records)[("a", BASE)].median_cost_usd, 2.0)


class DelegationTest(unittest.TestCase):
    def test_confusion_counts_runs_by_expectation_and_whether_a_subagent_was_spawned(self) -> None:
        records: list[RunRecord] = [
            make_record("d1", BASE, spawn_count=2), make_record("d2", BASE), make_record("d3", BASE),
            make_record("w1", BASE, expectation=DelegationExpectation.WORTHWHILE, spawn_count=1),
            make_record("w2", BASE, expectation=DelegationExpectation.WORTHWHILE),
            make_record("d1", NEW),
        ]

        confusion: DelegationConfusion = delegation_confusion(records, BASE)

        self.assertEqual(
            (confusion.worthwhile_delegated, confusion.worthwhile_not_delegated, confusion.direct_delegated, confusion.direct_not_delegated),
            (1, 1, 1, 2),
        )
        self.assertAlmostEqual(confusion.unnecessary_delegation_rate or 0.0, 1 / 3)

    def test_subagent_cost_is_exact_when_subagents_ran_on_another_model(self) -> None:
        record: RunRecord = make_record(
            "a", BASE, cost_usd=1.0, spawn_count=1, subagent_models=(CHILD_MODEL,),
            spend_by_model=(make_spend(SESSION_MODEL, 0.8), make_spend(f"{CHILD_MODEL}-20261001", 0.2)),
        )

        self.assertEqual(subagent_cost_usd(record), 0.2)

    def test_subagent_cost_on_the_session_model_is_the_reported_cost_less_the_main_conversation_at_list_price(self) -> None:
        subagent_cost: float | UnsplitCause = subagent_cost_usd(shared_model_record())

        assert not isinstance(subagent_cost, UnsplitCause)
        self.assertAlmostEqual(subagent_cost, SHARED_MODEL_SUBAGENT_COST_USD, places=12)

    def test_a_session_model_cost_the_list_price_does_not_reproduce_stays_unsplit(self) -> None:
        record: RunRecord = shared_model_record(cost_usd=SHARED_MODEL_COST_USD * 1.01)

        self.assertIs(subagent_cost_usd(record), UnsplitCause.COST_NOT_REPRODUCED)

    def test_a_session_model_without_a_derived_list_price_stays_unsplit(self) -> None:
        record: RunRecord = shared_model_record(model="claude-mythical-1")
        record = dataclasses.replace(record, session_model="claude-mythical-1")

        self.assertIs(subagent_cost_usd(record), UnsplitCause.NO_LIST_PRICE)

    def test_the_session_model_stays_unsplit_when_the_main_conversation_share_is_unknown(self) -> None:
        self.assertIs(
            subagent_cost_usd(shared_model_record(main_conversation_tokens=None)),
            UnsplitCause.MAIN_CONVERSATION_TOKENS_UNKNOWN,
        )

    def test_a_record_stored_before_token_counts_were_kept_stays_unsplit_on_a_shared_model(self) -> None:
        record: RunRecord = make_record("a", BASE, spawn_count=1, subagent_models=(f"{SESSION_MODEL}[1m]",))

        self.assertIs(subagent_cost_usd(record), UnsplitCause.TOKENS_NOT_RECORDED)

    def test_subagents_on_the_session_model_and_on_another_model_add_up(self) -> None:
        record: RunRecord = dataclasses.replace(
            shared_model_record(),
            subagent_models=(SESSION_MODEL, CHILD_MODEL),
            spend_by_model=(
                make_spend(SESSION_MODEL, SHARED_MODEL_COST_USD, tokens=MAIN_CONVERSATION_TOKENS + SUBAGENT_TOKENS,
                           main_conversation_tokens=MAIN_CONVERSATION_TOKENS),
                make_spend(CHILD_MODEL, 0.25),
            ),
        )

        subagent_cost: float | UnsplitCause = subagent_cost_usd(record)

        assert not isinstance(subagent_cost, UnsplitCause)
        self.assertAlmostEqual(subagent_cost, SHARED_MODEL_SUBAGENT_COST_USD + 0.25, places=12)

    def test_subagent_cost_is_unknown_when_no_subagent_model_was_observed(self) -> None:
        record: RunRecord = make_record("a", BASE, spawn_count=1)

        self.assertIs(subagent_cost_usd(record), UnsplitCause.SUBAGENT_MODEL_NOT_OBSERVED)

    def test_a_run_without_subagents_spent_nothing_on_them(self) -> None:
        self.assertEqual(subagent_cost_usd(make_record("a", BASE)), 0.0)

    def test_parent_model_cost_share_per_arm(self) -> None:
        records: list[RunRecord] = [
            make_record("a", BASE, spend_by_model=(make_spend(SESSION_MODEL, 3.0), make_spend(CHILD_MODEL, 1.0))),
            make_record("a", NEW, spend_by_model=(make_spend(SESSION_MODEL, 1.0), make_spend(CHILD_MODEL, 1.0))),
        ]

        self.assertEqual(parent_model_cost_share(records, BASE), 0.75)
        self.assertEqual(parent_model_cost_share(records, NEW), 0.5)


class HeadroomTest(unittest.TestCase):
    def test_no_room_when_direct_tasks_rarely_spawn_and_subagents_cost_little(self) -> None:
        records: list[RunRecord] = [make_record(f"d{index}", BASE, cost_usd=1.0) for index in range(10)]

        headroom: Headroom = measure_headroom(records, BASE)

        self.assertEqual(headroom.spawn_share, 0.0)
        self.assertEqual(headroom.known_subagent_cost_share, 0.0)
        self.assertIs(headroom.has_room_to_save, False)

    def test_room_when_direct_tasks_spawn_often(self) -> None:
        records: list[RunRecord] = [make_record(f"d{index}", BASE) for index in range(8)]
        records += [
            make_record("d8", BASE, spawn_count=1, subagent_models=(CHILD_MODEL,),
                        spend_by_model=(make_spend(SESSION_MODEL, 0.9), make_spend(CHILD_MODEL, 0.1))),
            make_record("d9", BASE, spawn_count=1, subagent_models=(CHILD_MODEL,),
                        spend_by_model=(make_spend(SESSION_MODEL, 0.9), make_spend(CHILD_MODEL, 0.1))),
        ]

        headroom: Headroom = measure_headroom(records, BASE)

        self.assertEqual(headroom.spawn_share, 0.2)
        self.assertIs(headroom.has_room_to_save, True)

    def test_undetermined_when_the_unsplit_runs_could_tip_the_cost_share(self) -> None:
        records: list[RunRecord] = [make_record(f"d{index}", BASE) for index in range(11)]
        records.append(
            make_record("w", BASE, expectation=DelegationExpectation.WORTHWHILE, spawn_count=3, subagent_models=(SESSION_MODEL,))
        )

        headroom: Headroom = measure_headroom(records, BASE)

        self.assertEqual(headroom.runs_with_unsplit_cost, 1)
        self.assertEqual(headroom.unsplit_runs_by_cause, {UnsplitCause.TOKENS_NOT_RECORDED: 1})
        self.assertIsNone(headroom.has_room_to_save)

    def test_a_split_shared_model_run_counts_toward_the_cost_share_and_a_mismatched_one_is_counted_unsplit(self) -> None:
        records: list[RunRecord] = [
            shared_model_record("split"),
            shared_model_record("mismatched", cost_usd=SHARED_MODEL_COST_USD * 1.01),
        ]

        headroom: Headroom = measure_headroom(records, BASE)

        self.assertAlmostEqual(headroom.known_subagent_cost_usd, SHARED_MODEL_SUBAGENT_COST_USD, places=12)
        self.assertEqual(headroom.unsplit_runs_by_cause, {UnsplitCause.COST_NOT_REPRODUCED: 1})

    def test_only_the_baseline_arm_is_measured(self) -> None:
        records: list[RunRecord] = [make_record("d", BASE), make_record("d", NEW, spawn_count=4)]

        self.assertEqual(measure_headroom(records, BASE).direct_runs_with_spawn, 0)


class OtherMeasuresTest(unittest.TestCase):
    def test_consecutive_pass_rate_needs_three_repeats_that_all_pass(self) -> None:
        records: list[RunRecord] = [make_record("steady", BASE, repeat=repeat) for repeat in (1, 2, 3)]
        records += [
            make_record("flaky", BASE, repeat=1), make_record("flaky", BASE, repeat=2, outcome=RunOutcome.FAILED),
            make_record("flaky", BASE, repeat=3), make_record("once", BASE, repeat=1),
        ]

        self.assertEqual(consecutive_pass_rate(list(summarize(records).values())), 0.5)

    def test_runs_not_priced_at_list_price_are_named(self) -> None:
        records: list[RunRecord] = [
            make_record("a", BASE),
            make_record("b", BASE, spend_by_model=(make_spend(SESSION_MODEL, 1.0, cost_basis="managed"),)),
        ]

        self.assertEqual(runs_priced_off_list(records), ["b__no_skill__r1"])


if __name__ == "__main__":
    unittest.main()
