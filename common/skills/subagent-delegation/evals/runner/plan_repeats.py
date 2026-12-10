"""Print how many repeats per case the second-stage evaluation needs, judged from the measured baseline.

Example:

  python3 plan_repeats.py --suite-dir <private root>/runs/tier1-opus

The rule and the simulation behind it are described in `evals/README.md` and
`delegation_eval/repeat_plan.py`.
"""

import argparse
import sys
from pathlib import Path

from delegation_eval.arms import Arm
from delegation_eval.repeat_plan import (
    MAXIMUM_REPEATS,
    REQUIRED_POWER,
    SIMULATED_EVALUATIONS,
    SIMULATION_BOOTSTRAP_RESAMPLES,
    RepeatPlan,
    RepeatPlanUnavailable,
    plan_repeats,
)
from delegation_eval.run_records import RunRecord, RunStore


def parse_arguments(arguments: list[str]) -> argparse.Namespace:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--suite-dir", type=Path, required=True)
    parser.add_argument("--baseline", default=Arm.NO_SKILL.value)
    return parser.parse_args(arguments)


def build_plan_text(plan: RepeatPlan) -> str:
    lines: list[str] = [
        "# 2단계 평가의 과제당 반복 횟수",
        "",
        f"- 측정한 기준선의 과제당 반복: {plan.measured_repeats}회",
        f"- 판정력 기준: 참값이 15% 하락일 때 통과당 달러 비용의 95% 신뢰구간 상한이 0 미만일 확률 {REQUIRED_POWER:.0%} 이상",
        f"- 모의 평가 {SIMULATED_EVALUATIONS:,}회, 평가마다 부트스트랩 {SIMULATION_BOOTSTRAP_RESAMPLES:,}회",
        "",
        "| 과제당 반복 | 판정력 |",
        "| --- | --- |",
    ]
    lines += [f"| {power.repeats} | {power.power:.0%} |" for power in plan.powers]
    lines.append("")
    if plan.sufficient_repeats is None:
        lines.append(
            f"- 판정: 판정력 부족 ({MAXIMUM_REPEATS}회로도 {REQUIRED_POWER:.0%}에 못 미침). "
            "승격은 점추정과 실행 기록 확인을 보고 사용자가 정합니다."
        )
    else:
        lines.append(f"- 판정: 과제당 {plan.sufficient_repeats}회면 충분합니다.")
    lines.append("- 주의: 과제마다 몇 번 안 되는 측정 실행에서 다시 뽑으므로 실제 편차보다 작게 잡혀, 판정력이 높게 나옵니다.")
    return "\n".join(lines) + "\n"


def main(arguments: list[str]) -> int:
    options: argparse.Namespace = parse_arguments(arguments)
    records: list[RunRecord] = RunStore(options.suite_dir).load_records()
    if not records:
        print(f"no run records under {options.suite_dir}")
        return 2
    try:
        plan: RepeatPlan = plan_repeats(records, Arm(options.baseline))
    except RepeatPlanUnavailable as reason:
        print(f"과제당 반복 횟수를 정할 수 없습니다: {reason}")
        return 1
    print(build_plan_text(plan), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
