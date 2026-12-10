import unittest
from collections.abc import Sequence

from delegation_eval.arms import Arm
from delegation_eval.repeat_plan import RepeatPlan, RepeatPlanUnavailable, RepeatPower, plan_repeats
from delegation_eval.run_records import RunOutcome, RunRecord
from plan_repeats import build_plan_text
from tests.support import make_record

BASE: Arm = Arm.NO_SKILL
TEST_SIMULATIONS: int = 40
CASE_COUNT: int = 6


def baseline_with_spread(costs_by_repeat: Sequence[float], repeats: int = 3) -> list[RunRecord]:
    """Each case costs its own base amount times the factor of each repeat, and every run passes."""
    records: list[RunRecord] = []
    for index in range(CASE_COUNT):
        case_cost: float = 1.0 + index
        for repeat in range(1, repeats + 1):
            factor: float = costs_by_repeat[(repeat - 1) % len(costs_by_repeat)]
            records.append(make_record(f"case-{index}", BASE, repeat=repeat, cost_usd=case_cost * factor))
    return records


def plan_of(records: Sequence[RunRecord]) -> RepeatPlan:
    return plan_repeats(records, BASE, simulations=TEST_SIMULATIONS)


class RepeatPlanTest(unittest.TestCase):
    def test_a_steady_baseline_needs_no_extra_repeats(self) -> None:
        plan: RepeatPlan = plan_of(baseline_with_spread([1.0, 1.01, 0.99]))

        self.assertEqual(plan.measured_repeats, 3)
        self.assertEqual([power.repeats for power in plan.powers], [3, 4, 5])
        self.assertGreaterEqual(plan.powers[0].power, 0.8)
        self.assertEqual(plan.sufficient_repeats, 3)

    def test_a_noisy_baseline_needs_more_repeats_or_lacks_power(self) -> None:
        plan: RepeatPlan = plan_of(baseline_with_spread([0.3, 1.0, 3.0]))

        self.assertLess(plan.powers[0].power, 0.8)
        self.assertNotEqual(plan.sufficient_repeats, 3)

    def test_the_same_baseline_gives_the_same_plan(self) -> None:
        records: list[RunRecord] = baseline_with_spread([0.6, 1.0, 1.5])

        self.assertEqual(plan_of(records), plan_of(records))

    def test_a_case_without_a_baseline_cost_is_left_out_as_in_the_cost_comparison(self) -> None:
        records: list[RunRecord] = baseline_with_spread([0.6, 1.0, 1.5])
        unpriced: list[RunRecord] = [make_record("zz-unpriced", BASE, repeat=repeat, cost_usd=None) for repeat in (1, 2, 3)]

        self.assertEqual(plan_of(records + unpriced), plan_of(records))

    def test_failed_baseline_runs_count_their_cost_but_no_pass(self) -> None:
        steady: list[RunRecord] = baseline_with_spread([1.0, 1.01, 0.99])
        flaky: list[RunRecord] = [
            make_record(record.key.case, BASE, repeat=record.key.repeat, cost_usd=record.cost_usd,
                        outcome=RunOutcome.FAILED if record.key.repeat == 2 else RunOutcome.PASSED)
            for record in steady
        ]

        self.assertLess(plan_of(flaky).powers[0].power, plan_of(steady).powers[0].power)

    def test_a_baseline_that_never_passed_has_no_cost_per_pass_to_plan_from(self) -> None:
        records: list[RunRecord] = [
            make_record(f"case-{index}", BASE, repeat=repeat, outcome=RunOutcome.FAILED)
            for index in range(CASE_COUNT)
            for repeat in (1, 2, 3)
        ]

        with self.assertRaisesRegex(RepeatPlanUnavailable, "no baseline pass"):
            plan_of(records)

    def test_an_empty_baseline_cannot_be_planned_from(self) -> None:
        other_arm_only: list[RunRecord] = [make_record("case-0", Arm.NEW_SKILL, repeat=repeat) for repeat in (1, 2, 3)]

        with self.assertRaisesRegex(RepeatPlanUnavailable, "no final runs"):
            plan_of(other_arm_only)

    def test_a_single_repeat_shows_no_spread_to_plan_from(self) -> None:
        records: list[RunRecord] = baseline_with_spread([1.0], repeats=1)

        with self.assertRaisesRegex(RepeatPlanUnavailable, "fewer than 2 final runs"):
            plan_of(records)

    def test_runs_to_repeat_do_not_count_as_measured_repeats(self) -> None:
        records: list[RunRecord] = baseline_with_spread([1.0, 1.01, 0.99], repeats=2)
        records.append(make_record("case-0", BASE, repeat=3, outcome=RunOutcome.HARNESS_ERROR))

        self.assertEqual(plan_of(records).measured_repeats, 2)


class PlanTextTest(unittest.TestCase):
    def test_names_the_smallest_sufficient_repeat_count(self) -> None:
        plan: RepeatPlan = RepeatPlan(
            measured_repeats=3, powers=(RepeatPower(repeats=3, power=0.62), RepeatPower(repeats=4, power=0.83))
        )

        text: str = build_plan_text(plan)

        self.assertIn("| 3 | 62% |", text)
        self.assertIn("| 4 | 83% |", text)
        self.assertIn("과제당 4회", text)

    def test_says_the_evaluation_lacks_power_when_no_count_reaches_the_target(self) -> None:
        plan: RepeatPlan = RepeatPlan(
            measured_repeats=3,
            powers=(RepeatPower(repeats=3, power=0.3), RepeatPower(repeats=4, power=0.4), RepeatPower(repeats=5, power=0.5)),
        )

        self.assertIn("판정력 부족", build_plan_text(plan))


if __name__ == "__main__":
    unittest.main()
