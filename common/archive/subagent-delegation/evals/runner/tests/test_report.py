import unittest

from delegation_eval.arms import Arm
from delegation_eval.cases import CaseKind, DelegationExpectation
from delegation_eval.run_records import RunOutcome, RunRecord, SuiteIdentity
from report import build_report
from tests.support import SESSION_MODEL, make_record, make_spend

IDENTITY: SuiteIdentity = SuiteIdentity(
    harness="claude-code", harness_version="2.1.335", model=SESSION_MODEL, effort="xhigh",
    config_snapshot_id="abc123abc123", price_basis="claude-code-list-price", permission_mode="dontAsk",
    reads_user_configuration=True,
)


def sample_records() -> list[RunRecord]:
    records: list[RunRecord] = []
    for index in range(4):
        records.append(make_record(f"direct-{index}", Arm.NO_SKILL, cost_usd=2.0, spawn_count=1 if index == 0 else 0,
                                   subagent_models=("claude-haiku-5-5",) if index == 0 else (),
                                   spend_by_model=(make_spend(SESSION_MODEL, 1.5), make_spend("claude-haiku-5-5", 0.5)) if index == 0 else None))
        records.append(make_record(f"direct-{index}", Arm.NEW_SKILL, cost_usd=1.2))
    records.append(make_record("coexist", Arm.NO_SKILL, kind=CaseKind.COEXISTENCE, expectation=DelegationExpectation.WORTHWHILE, spawn_count=3, subagent_models=(SESSION_MODEL,)))
    records.append(make_record("coexist", Arm.NEW_SKILL, kind=CaseKind.COEXISTENCE, expectation=DelegationExpectation.WORTHWHILE, spawn_count=1, subagent_models=(SESSION_MODEL,)))
    records.append(make_record("broken", Arm.NEW_SKILL, outcome=RunOutcome.HARNESS_ERROR))
    return records


class ReportTest(unittest.TestCase):
    def setUp(self) -> None:
        self.report: str = build_report(IDENTITY, sample_records(), Arm.NO_SKILL, Arm.NEW_SKILL)

    def test_names_the_evaluated_skill_content_and_counts_runs_that_did_not_record_it(self) -> None:
        records: list[RunRecord] = [
            make_record("review", Arm.NO_SKILL),
            make_record("review", Arm.NEW_SKILL, evaluated_skill_id="0123456789ab"),
            make_record("lookup", Arm.NEW_SKILL),
        ]

        report: str = build_report(IDENTITY, records, Arm.NO_SKILL, Arm.NEW_SKILL)

        self.assertIn("평가한 스킬 내용: 0123456789ab", report)
        self.assertIn("스킬 내용이 기록되지 않은 실행: 1회", report)

    def test_names_the_batch_identity_so_comparisons_can_be_checked(self) -> None:
        self.assertIn("claude-code 2.1.335", self.report)
        self.assertIn("설정 스냅샷: abc123abc123", self.report)

    def test_lists_each_paired_case_and_counts_runs_to_repeat(self) -> None:
        self.assertIn("| direct-0 | past-task | direct | 1/1 | 1/1 | $2.00 | $1.20 | 1 | 0 |", self.report)
        self.assertIn("| new_skill | 5 | 0 | 0 | 1 |", self.report)

    def test_states_the_verdicts_on_pass_rate_and_cost(self) -> None:
        self.assertIn("판정: 기준 안", self.report)
        self.assertIn("목표: 15% 이상 하락하고 95% 신뢰구간의 상한이 0 미만: 충족", self.report)

    def test_flags_a_dedicated_skill_whose_spawn_count_dropped(self) -> None:
        self.assertIn("coexist: 서브에이전트 생성 수 기준 3, 후보 1 (줄어듦: 실행 기록 확인)", self.report)

    def test_reports_the_headroom_inputs_and_the_unnecessary_delegation_rate(self) -> None:
        self.assertIn("서브에이전트를 띄운 비율: 25% (1/4)", self.report)
        self.assertIn("나누지 못한 실행 1건", self.report)
        self.assertIn("  - 종류별 토큰 수를 남기기 전에 저장된 기록: 1건", self.report)
        self.assertIn("판정: 절감 여지 있음", self.report)
        self.assertIn("| no_skill | 1 | 0 | 1 | 3 | 25% |", self.report)

    def test_a_batch_without_an_identity_file_still_reports(self) -> None:
        self.assertIn("묶음 정보 파일(suite.json)이 없습니다", build_report(None, sample_records(), Arm.NO_SKILL, Arm.NEW_SKILL))


if __name__ == "__main__":
    unittest.main()
