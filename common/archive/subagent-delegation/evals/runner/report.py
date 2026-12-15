"""Print the comparison of two arms of one batch as a Markdown report.

Example:

  python3 report.py --suite-dir <private root>/runs/tier1-opus

The promotion criteria this report checks are described in `evals/README.md`.
"""

import argparse
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from delegation_eval.arms import Arm
from delegation_eval.cases import CaseKind, DelegationExpectation
from delegation_eval.cost_split import UnsplitCause
from delegation_eval.run_records import RunRecord, RunStore, SuiteIdentity
from delegation_eval.statistics import (
    CaseArmSummary,
    CasePair,
    DelegationConfusion,
    Distribution,
    Headroom,
    PassRateComparison,
    RelativeChange,
    compare_cost,
    compare_cost_per_pass,
    compare_duration,
    compare_parent_context_peak,
    compare_pass_rates,
    consecutive_pass_rate,
    delegation_confusion,
    describe,
    final_records,
    measure_headroom,
    pair_cases,
    parent_model_cost_share,
    runs_priced_off_list,
    summarize,
)


def parse_arguments(arguments: list[str]) -> argparse.Namespace:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--suite-dir", type=Path, required=True)
    parser.add_argument("--baseline", default=Arm.NO_SKILL.value)
    parser.add_argument("--candidate", default=Arm.NEW_SKILL.value)
    return parser.parse_args(arguments)


def build_report(identity: SuiteIdentity | None, records: Sequence[RunRecord], baseline: Arm, candidate: Arm) -> str:
    summaries: dict[tuple[str, Arm], CaseArmSummary] = summarize(records)
    pairs: list[CasePair] = pair_cases(summaries, baseline, candidate)
    worthwhile_pairs: list[CasePair] = [
        pair for pair in pairs if pair.baseline.expectation is DelegationExpectation.WORTHWHILE
    ]
    delegated_pairs: list[CasePair] = [
        pair for pair in pairs if pair.baseline.runs_with_spawn > 0 or pair.candidate.runs_with_spawn > 0
    ]
    sections: list[str] = [
        _identity_section(identity),
        _evaluated_skill_section(records),
        _outcome_section(records),
        _case_table(pairs, baseline, candidate),
        _pass_rate_section(compare_pass_rates(pairs), summaries, baseline, candidate),
        _change_section(
            "통과당 달러 비용",
            compare_cost_per_pass(pairs),
            target_note="목표: 15% 이상 하락하고 95% 신뢰구간의 상한이 0 미만",
            show_target=True,
        ),
        _change_section("위임할 가치가 있는 과제의 실행 시간", compare_duration(worthwhile_pairs)),
        _change_section("위임할 가치가 있는 과제의 부모 컨텍스트 최고치", compare_parent_context_peak(worthwhile_pairs)),
        _delegation_section(records, baseline, candidate),
        _coexistence_section(pairs),
        _headroom_section(measure_headroom(records, baseline), delegated_pairs),
        _parent_share_section(records, baseline, candidate),
        _distribution_section(records, baseline, candidate),
        _price_basis_section(records),
    ]
    return "\n\n".join(section for section in sections if section) + "\n"


def _identity_section(identity: SuiteIdentity | None) -> str:
    if identity is None:
        return "# 평가 보고서\n\n묶음 정보 파일(suite.json)이 없습니다."
    return "\n".join(
        [
            "# 평가 보고서",
            "",
            f"- 하네스: {identity.harness} {identity.harness_version}",
            f"- 모델과 추론 강도: {identity.model}, {identity.effort}",
            f"- 설정 스냅샷: {identity.config_snapshot_id}",
            f"- 가격 기준: {identity.price_basis}",
            f"- 권한 모드: {identity.permission_mode}, 사용자 설정 읽음: {identity.reads_user_configuration}",
        ]
    )


def _evaluated_skill_section(records: Sequence[RunRecord]) -> str:
    """Which content of the evaluated skill the runs of the arms that include it had installed."""
    skill_runs: list[RunRecord] = [record for record in final_records(records) if record.key.arm.includes_skill]
    if not skill_runs:
        return ""
    known_ids: list[str] = sorted({record.evaluated_skill_id for record in skill_runs if record.evaluated_skill_id})
    unrecorded: int = sum(1 for record in skill_runs if record.evaluated_skill_id is None)
    lines: list[str] = [f"- 평가한 스킬 내용: {_names(known_ids)}"]
    if unrecorded:
        lines.append(f"- 스킬 내용이 기록되지 않은 실행: {unrecorded}회 (이 기록을 남기기 전에 돈 실행)")
    return "\n".join(lines)


def _outcome_section(records: Sequence[RunRecord]) -> str:
    lines: list[str] = ["## 구성별 실행 결과", "", "| 구성 | 통과 | 실패 | 한도 도달 | 다시 돌릴 실행 |", "| --- | --- | --- | --- | --- |"]
    final: list[RunRecord] = final_records(records)
    for arm in Arm:
        counts: Counter[str] = Counter(record.outcome.value for record in final if record.key.arm is arm)
        unfinished: int = sum(1 for record in records if record.key.arm is arm and not record.outcome.is_final)
        if counts or unfinished:
            lines.append(
                f"| {arm.value} | {counts['passed']} | {counts['failed']} | {counts['limit_reached']} | {unfinished} |"
            )
    return "\n".join(lines)


def _case_table(pairs: Sequence[CasePair], baseline: Arm, candidate: Arm) -> str:
    lines: list[str] = [
        "## 과제별 결과",
        "",
        f"기준 구성은 {baseline.value}, 후보 구성은 {candidate.value}입니다. 비용과 생성 수는 반복 실행의 중앙값입니다.",
        "",
        "| 과제 | 유형 | 위임 기대 | 통과 (기준) | 통과 (후보) | 비용 (기준) | 비용 (후보) | 생성 수 (기준) | 생성 수 (후보) |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for pair in pairs:
        lines.append(
            f"| {pair.baseline.case} | {pair.baseline.kind.value} | {pair.baseline.expectation.value} "
            f"| {pair.baseline.passes}/{pair.baseline.runs} | {pair.candidate.passes}/{pair.candidate.runs} "
            f"| {_dollars(pair.baseline.median_cost_usd)} | {_dollars(pair.candidate.median_cost_usd)} "
            f"| {pair.baseline.median_spawn_count:g} | {pair.candidate.median_spawn_count:g} |"
        )
    return "\n".join(lines)


def _pass_rate_section(
    comparison: PassRateComparison, summaries: dict[tuple[str, Arm], CaseArmSummary], baseline: Arm, candidate: Arm
) -> str:
    return "\n".join(
        [
            "## 통과율 (퇴행 방지 기준)",
            "",
            f"- 판정: {'기준 안' if comparison.within_guard else '기준 밖'} (순 퇴행 한 과제 이내, 위임하면 안 되는 과제의 퇴행 0건)",
            f"- 나빠진 과제: {_names(comparison.regressed_cases)}",
            f"- 나아진 과제: {_names(comparison.improved_cases)}",
            f"- 위임하면 안 되는 과제 가운데 나빠진 것: {_names(comparison.critical_regressions)}",
            f"- 실행 기록을 열어 볼 과제 (기준에서 통과한 적이 있는데 후보에서 실패가 있음): {_names(comparison.cases_to_review)}",
            f"- 세 번 연속 통과한 과제의 비율: 기준 {_percent(_consecutive(summaries, baseline))}, 후보 {_percent(_consecutive(summaries, candidate))}",
        ]
    )


def _consecutive(summaries: dict[tuple[str, Arm], CaseArmSummary], arm: Arm) -> float | None:
    return consecutive_pass_rate([summary for (_, summary_arm), summary in summaries.items() if summary_arm is arm])


def _change_section(title: str, change: RelativeChange | None, target_note: str = "", show_target: bool = False) -> str:
    if change is None:
        return f"## {title}\n\n비교할 값이 없습니다."
    lines: list[str] = [
        f"## {title}",
        "",
        f"- 기준 {change.baseline_value:,.3f}, 후보 {change.candidate_value:,.3f}",
        f"- 변화: {change.change:+.1%} (95% 신뢰구간 {change.interval_low:+.1%} ~ {change.interval_high:+.1%})",
    ]
    if show_target:
        lines.append(f"- {target_note}: {'충족' if change.meets_cost_reduction_target else '미충족'}")
    lines.append(f"- 나빠진 쪽으로 실행 기록을 열어 볼 기준(5% 초과 또는 구간 하한이 0 초과): {'해당' if change.needs_review_as_worse else '해당 없음'}")
    return "\n".join(lines)


def _delegation_section(records: Sequence[RunRecord], baseline: Arm, candidate: Arm) -> str:
    lines: list[str] = [
        "## 위임 판단",
        "",
        "| 구성 | 가치 있음·위임함 | 가치 있음·안 함 | 위임 금물·위임함 | 위임 금물·안 함 | 불필요한 위임 비율 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for arm in (baseline, candidate):
        confusion: DelegationConfusion = delegation_confusion(records, arm)
        lines.append(
            f"| {arm.value} | {confusion.worthwhile_delegated} | {confusion.worthwhile_not_delegated} "
            f"| {confusion.direct_delegated} | {confusion.direct_not_delegated} | {_percent(confusion.unnecessary_delegation_rate)} |"
        )
    return "\n".join(lines)


def _coexistence_section(pairs: Sequence[CasePair]) -> str:
    coexistence_pairs: list[CasePair] = [pair for pair in pairs if pair.baseline.kind is CaseKind.COEXISTENCE]
    if not coexistence_pairs:
        return ""
    lines: list[str] = ["## 전용 스킬 공존 확인", ""]
    for pair in coexistence_pairs:
        reduced: bool = pair.candidate.median_spawn_count < pair.baseline.median_spawn_count
        lines.append(
            f"- {pair.baseline.case}: 서브에이전트 생성 수 기준 {pair.baseline.median_spawn_count:g}, "
            f"후보 {pair.candidate.median_spawn_count:g} ({'줄어듦: 실행 기록 확인' if reduced else '줄지 않음'})"
        )
    return "\n".join(lines)


UNSPLIT_CAUSE_TITLES: dict[UnsplitCause, str] = {
    UnsplitCause.SUBAGENT_MODEL_NOT_OBSERVED: "서브에이전트가 돈 모델이 실행 기록에 없음",
    UnsplitCause.TOKENS_NOT_RECORDED: "종류별 토큰 수를 남기기 전에 저장된 기록",
    UnsplitCause.MAIN_CONVERSATION_TOKENS_UNKNOWN: "실행 기록으로 부모 몫의 토큰을 다 셀 수 없음",
    UnsplitCause.NO_LIST_PRICE: "가격표에 없는 모델",
    UnsplitCause.COST_NOT_REPRODUCED: "가격표로 다시 계산한 비용이 보고된 비용과 다름",
}


def _headroom_section(headroom: Headroom, delegated_pairs: Sequence[CasePair]) -> str:
    verdicts: dict[bool | None, str] = {
        True: "절감 여지 있음",
        False: "절감 여지 없음",
        None: "판단할 수 없음 (위임하면 안 되는 과제의 실행이 없거나, 서브에이전트가 쓴 비용을 나누지 못한 실행이 있음)",
    }
    lines: list[str] = [
        "## 기준선의 절감 여지",
        "",
        f"- 위임하면 안 되는 과제의 실행 가운데 서브에이전트를 띄운 비율: {_percent(headroom.spawn_share)} ({headroom.direct_runs_with_spawn}/{headroom.direct_runs})",
        f"- 기준선 비용 가운데 서브에이전트가 쓴 것으로 확인된 비중: {_percent(headroom.known_subagent_cost_share)} (나누지 못한 실행 {headroom.runs_with_unsplit_cost}건)",
    ]
    for cause, count in headroom.unsplit_runs_by_cause.items():
        lines.append(f"  - {UNSPLIT_CAUSE_TITLES[cause]}: {count}건")
    lines.append(f"- 판정: {verdicts[headroom.has_room_to_save]}")
    if headroom.has_room_to_save is not True and delegated_pairs:
        lines.append("- 위임이 일어난 과제만 모은 비교 (절감 여지가 없을 때 보는 값):")
        for title, change in (
            ("달러 비용", compare_cost(delegated_pairs)),
            ("부모 컨텍스트 최고치", compare_parent_context_peak(delegated_pairs)),
            ("실행 시간", compare_duration(delegated_pairs)),
        ):
            lines.append(f"  - {title}: {'값 없음' if change is None else f'{change.change:+.1%}'}")
    return "\n".join(lines)


def _parent_share_section(records: Sequence[RunRecord], baseline: Arm, candidate: Arm) -> str:
    return "\n".join(
        [
            "## 세션 모델이 쓴 비용의 비중",
            "",
            f"- {baseline.value}: {_percent(parent_model_cost_share(records, baseline))}",
            f"- {candidate.value}: {_percent(parent_model_cost_share(records, candidate))}",
        ]
    )


def _distribution_section(records: Sequence[RunRecord], baseline: Arm, candidate: Arm) -> str:
    lines: list[str] = ["## 분포", "", "| 구성 | 지표 | 평균 | 중앙값 | p90 | 최댓값 |", "| --- | --- | --- | --- | --- | --- |"]
    final: list[RunRecord] = final_records(records)
    for arm in (baseline, candidate):
        arm_records: list[RunRecord] = [record for record in final if record.key.arm is arm]
        metrics: list[tuple[str, Distribution | None]] = [
            ("달러 비용", describe([record.cost_usd for record in arm_records if record.cost_usd is not None])),
            ("실행 시간(초)", describe([record.duration_seconds for record in arm_records])),
            ("부모 컨텍스트 최고치(토큰)", describe([float(record.parent_context_peak_tokens) for record in arm_records])),
        ]
        for title, distribution in metrics:
            if distribution is not None:
                lines.append(
                    f"| {arm.value} | {title} | {distribution.mean:,.2f} | {distribution.median:,.2f} "
                    f"| {distribution.p90:,.2f} | {distribution.maximum:,.2f} |"
                )
    return "\n".join(lines)


def _price_basis_section(records: Sequence[RunRecord]) -> str:
    off_list: list[str] = runs_priced_off_list(records)
    if not off_list:
        return ""
    return "## 주의\n\n정가가 아닌 가격으로 계산된 실행이 있어 비용 판정에 쓸 수 없습니다: " + ", ".join(off_list)


def _names(names: Sequence[str]) -> str:
    return ", ".join(names) if names else "없음"


def _percent(rate: float | None) -> str:
    return "값 없음" if rate is None else f"{rate:.0%}"


def _dollars(amount: float | None) -> str:
    return "값 없음" if amount is None else f"${amount:.2f}"


def main(arguments: list[str]) -> int:
    options: argparse.Namespace = parse_arguments(arguments)
    store: RunStore = RunStore(options.suite_dir)
    records: list[RunRecord] = store.load_records()
    if not records:
        print(f"no run records under {options.suite_dir}")
        return 2
    print(build_report(store.read_identity(), records, Arm(options.baseline), Arm(options.candidate)), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
