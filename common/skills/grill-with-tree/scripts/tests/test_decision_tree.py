"""Behavior of the read-only tree commands, checked against fictional trees in fixtures/."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import textwrap
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SCRIPTS_DIR: Path = Path(__file__).resolve().parent.parent
FIXTURES: Path = Path(__file__).resolve().parent / "fixtures"
sys.path.insert(0, str(SCRIPTS_DIR))

import decision_tree as dt  # noqa: E402  (the script lives one folder up and is not a package)


def read_fixture(name: str) -> dt.DecisionTree:
    return dt.TreeReader().read(FIXTURES / name)


def write_tree(folder: Path, name: str, body: str) -> Path:
    path: Path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(body).lstrip("\n"), encoding="utf-8")
    return path


def run_main(arguments: list[str]) -> tuple[int, str, str]:
    stdout: io.StringIO = io.StringIO()
    stderr: io.StringIO = io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        exit_code: int = dt.main(arguments)
    return exit_code, stdout.getvalue(), stderr.getvalue()


class ReadingTest(unittest.TestCase):
    def test_single_document_reads_nodes_parents_and_position(self) -> None:
        tree: dt.DecisionTree = read_fixture("library-loans.md")

        self.assertEqual([node.node_id for node in tree.axes()], ["A", "B", "C"])
        self.assertEqual(tree.find("B.3.1").parent_id, "B.3")
        self.assertEqual(tree.depth_of(tree.find("B.3.1")), 3)
        self.assertEqual(tree.position_id, "B")
        self.assertEqual([prerequisite.node_id for prerequisite in tree.find("B.2").prerequisites], ["C.1"])

    def test_session_log_lines_do_not_belong_to_the_last_node(self) -> None:
        tree: dt.DecisionTree = read_fixture("library-loans.md")

        body_text: str = "\n".join(line.text for line in tree.find("C.1").body)

        self.assertNotIn("다시 보지 않았다", body_text)

    def test_split_files_are_placed_under_the_decision_holding_their_link_line(self) -> None:
        tree: dt.DecisionTree = read_fixture("split/orders-decision-tree.md")

        self.assertEqual(len(tree.files), 3)
        self.assertIsNone(tree.find("B").parent_id)
        self.assertEqual(tree.find("B.2").parent_id, "B")
        self.assertEqual(tree.depth_of(tree.find("B.2.1")), 3)
        self.assertEqual(tree.find("C").prerequisites[0].node_id, "B.2")
        self.assertEqual(tree.read_findings, [])

    def test_position_prefers_a_decision_id_that_exists(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path: Path = write_tree(Path(folder), "tree.md", """
                ## Interview state

                - Position: R19 토론과 API 계약 논의를 마친 뒤 B.2

                ## Decision tree

                - B [settled] 축
                  - B.2 [open] 결정
            """)
            tree: dt.DecisionTree = dt.TreeReader().read(path)

        self.assertEqual(tree.position_id, "B.2")

    def test_position_is_read_only_from_the_interview_state_section(self) -> None:
        tree: dt.DecisionTree = read_fixture("old-format.md")

        self.assertEqual([node.node_id for node in tree.all_nodes()], ["A", "A.1", "B"])
        self.assertIsNone(tree.position_id)
        self.assertEqual(tree.find("A.1").prerequisites, [])


class CodeBlockTest(unittest.TestCase):
    def test_lines_inside_a_code_block_are_not_decisions_prerequisites_or_labels(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path: Path = write_tree(Path(folder), "tree.md", """
                - A [settled] 축
                  User decision (2026-11-01): 예시는 아래 모양으로 적는다.

                  ```markdown
                  - Z.1 [open] 예시 속 결정
                    Prerequisite: Q.9 없는 결정
                    User decision: 날짜 없이 적은 예시 줄
                  ```

                  - A.1 [open] 실제 결정
            """)
            tree: dt.DecisionTree = dt.TreeReader().read(path)

        self.assertEqual([node.node_id for node in tree.all_nodes()], ["A", "A.1"])
        self.assertEqual(tree.find("A.1").parent_id, "A")
        self.assertEqual(tree.find("A").prerequisites, [])
        self.assertEqual(dt.check_findings(tree), [])

    def test_a_shorter_fence_inside_a_longer_one_does_not_close_it(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path: Path = write_tree(Path(folder), "tree.md", """
                - A [settled] 축

                  ````markdown
                  ```text
                  - Z.1 [open] 안쪽 블록의 줄
                  ```
                  - Z.2 [open] 바깥 블록의 줄
                  ````

                  - A.1 [open] 실제 결정
            """)
            tree: dt.DecisionTree = dt.TreeReader().read(path)

        self.assertEqual([node.node_id for node in tree.all_nodes()], ["A", "A.1"])
        self.assertEqual(dt.check_findings(tree), [])

    def test_an_unclosed_code_block_is_an_error_at_the_line_that_opens_it(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path: Path = write_tree(Path(folder), "tree.md", """
                - A [settled] 축

                  ```text
                  예시를 적다가 블록을 닫지 않았다.

                  - A.1 [open] 블록에 삼켜진 결정
            """)
            findings: list[dt.Finding] = dt.check_findings(dt.TreeReader().read(path))
            exit_code: int = run_main(["check", str(path)])[0]

        self.assertEqual([(finding.severity, finding.code) for finding in findings], [(dt.Severity.ERROR, "unclosed-code-block")])
        self.assertEqual(findings[0].location.line_number, 3)
        self.assertEqual(exit_code, 1)


class MapTest(unittest.TestCase):
    def test_map_counts_statuses_and_lists_waiting_questions_and_interpretations(self) -> None:
        tree_map: dt.TreeMap = dt.build_map(read_fixture("library-loans.md"))

        self.assertEqual(tree_map.status_counts, {"open": 3, "blocked": 1, "settled": 5, "withdrawn": 0})
        self.assertEqual([node.node_id for node in tree_map.waiting_questions], ["B.3"])
        self.assertEqual([node.node_id for node, _, _ in tree_map.unconfirmed_interpretations], ["C.1"])
        axis_b: dt.AxisSummary = tree_map.axes[1]
        self.assertEqual((axis_b.decision_count, axis_b.max_depth), (5, 3))

    def test_map_spans_split_files(self) -> None:
        tree_map: dt.TreeMap = dt.build_map(read_fixture("split/orders-decision-tree.md"))

        self.assertEqual(sum(tree_map.status_counts.values()), 6)
        self.assertEqual([node.node_id for _, node in tree_map.outline], ["A", "B", "B.1", "B.2", "B.2.1", "C"])

    def test_map_json_is_valid_json(self) -> None:
        exit_code: int
        output: str
        exit_code, output, _ = run_main(["map", str(FIXTURES / "library-loans.md"), "--json"])

        payload: dict[str, object] = json.loads(output)
        self.assertEqual(exit_code, 0)
        self.assertEqual(payload["position"], "B")


class NextTest(unittest.TestCase):
    def test_unsettled_prerequisite_is_asked_before_the_decision_waiting_on_it(self) -> None:
        tree: dt.DecisionTree = read_fixture("library-loans.md")

        result: dt.NextDecision = dt.NextDecisionFinder(tree).find(tree.position_id)

        self.assertEqual(result.node.node_id, "C.1")
        self.assertIn("B.2 waits on C.1 (Prerequisite)", result.reasons)

    def test_sibling_is_asked_before_a_deeper_child(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path: Path = write_tree(Path(folder), "tree.md", """
                - A [settled] 축
                  - A.1 [settled] 앞 결정
                    - A.1.1 [open] 깊은 결정
                  - A.2 [open] 형제 결정
            """)
            result: dt.NextDecision = dt.NextDecisionFinder(dt.TreeReader().read(path)).find("A")

        self.assertEqual(result.node.node_id, "A.2")

    def test_open_axis_decision_comes_before_its_children(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path: Path = write_tree(Path(folder), "tree.md", """
                - A [open] 축의 자기 결정
                  - A.1 [open] 하위 결정
            """)
            result: dt.NextDecision = dt.NextDecisionFinder(dt.TreeReader().read(path)).find("A.1")

        self.assertEqual(result.node.node_id, "A")

    def test_search_moves_to_the_next_axis_and_wraps_around(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path: Path = write_tree(Path(folder), "tree.md", """
                - A [open] 첫 축
                - B [settled] 둘째 축
                  - B.1 [settled] 끝난 결정
                - C [settled] 셋째 축
            """)
            result: dt.NextDecision = dt.NextDecisionFinder(dt.TreeReader().read(path)).find("B")

        self.assertEqual(result.node.node_id, "A")
        self.assertIn("axis B has no decision that can be answered now", result.reasons)

    def test_withdrawn_prerequisite_leaves_nothing_to_ask(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path: Path = write_tree(Path(folder), "tree.md", """
                - A [settled] 축
                  - A.1 [withdrawn] 철회한 결정
                  - A.2 [blocked] 철회한 결정을 기다림
                    Prerequisite: A.1 철회한 결정
            """)
            result: dt.NextDecision = dt.NextDecisionFinder(dt.TreeReader().read(path)).find("A")

        self.assertIsNone(result.node)
        self.assertIn("only decisions that cannot be answered now remain: A.2", result.reasons)

    def test_blocked_decision_with_settled_prerequisites_is_returned_with_a_status_note(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path: Path = write_tree(Path(folder), "tree.md", """
                - A [settled] 축
                  - A.1 [settled] 앞 결정
                  - A.2 [blocked] 풀린 결정
                    Prerequisite: A.1 앞 결정
            """)
            result: dt.NextDecision = dt.NextDecisionFinder(dt.TreeReader().read(path)).find("A")

        self.assertEqual(result.node.node_id, "A.2")
        self.assertIn("A.2 is marked blocked but every prerequisite is settled; change it to open", result.reasons)

    def test_fully_settled_tree_has_no_next_decision(self) -> None:
        tree: dt.DecisionTree = read_fixture("old-format.md")
        tree.find("B").status_word = "settled"

        result: dt.NextDecision = dt.NextDecisionFinder(tree).find("B")

        self.assertIsNone(result.node)
        self.assertIn("every decision is settled or withdrawn", result.reasons)

    def test_from_option_overrides_the_recorded_position(self) -> None:
        exit_code: int
        output: str
        exit_code, output, _ = run_main(["next", str(FIXTURES / "split" / "orders-decision-tree.md"), "--from", "A", "--json"])

        payload: dict[str, object] = json.loads(output)
        self.assertEqual(exit_code, 0)
        self.assertEqual(payload["next"]["id"], "B.2")
        self.assertIn("current position is A, so the search starts in axis A", payload["reasons"])


class CheckTest(unittest.TestCase):
    def test_clean_trees_have_no_findings(self) -> None:
        for name in ("library-loans.md", "old-format.md", "split/orders-decision-tree.md"):
            with self.subTest(tree=name):
                self.assertEqual(dt.check_findings(read_fixture(name)), [])

    def test_broken_tree_reports_each_kind_of_problem(self) -> None:
        findings: list[dt.Finding] = dt.check_findings(read_fixture("broken.md"))

        codes: list[str] = sorted(finding.code for finding in findings)
        self.assertEqual(codes, sorted([
            "duplicate-id",
            "unknown-status",
            "missing-prerequisite",
            "prerequisite-cycle",
            "status-mismatch", "status-mismatch", "status-mismatch",
            "prerequisite-format",
            "label-format", "label-format", "label-format",
        ]))
        label_severities: set[dt.Severity] = {finding.severity for finding in findings if finding.code == "label-format"}
        self.assertEqual(label_severities, {dt.Severity.WARNING})
        mismatched: list[str] = sorted(finding.message.split()[0] for finding in findings if finding.code == "status-mismatch")
        self.assertEqual(mismatched, ["A.1", "A.2", "A.3"])

    def test_check_exit_code_reflects_errors(self) -> None:
        broken_exit: int = run_main(["check", str(FIXTURES / "broken.md")])[0]
        clean_exit: int = run_main(["check", str(FIXTURES / "library-loans.md")])[0]

        self.assertEqual((broken_exit, clean_exit), (1, 0))

    def test_old_style_labels_are_warnings_and_keep_exit_code_zero(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path: Path = write_tree(Path(folder), "tree.md", """
                - A [settled] 옛 형식 축
                  User decision: (가). 날짜 없이 적던 옛 줄
            """)
            findings: list[dt.Finding] = dt.check_findings(dt.TreeReader().read(path))
            exit_code: int = run_main(["check", str(path)])[0]

        self.assertEqual([(finding.severity, finding.code) for finding in findings], [(dt.Severity.WARNING, "label-format")])
        self.assertEqual(exit_code, 0)

    def test_split_file_problems_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            trunk: Path = write_tree(Path(folder), "pay-decision-tree.md", """
                - A [settled] 축
            """)
            write_tree(Path(folder), "pay-decision-tree/pay-decision-tree.B.md", """
                ---
                root: C
                parent: "[[pay-decision-tree]]"
                ---

                - B [open] 링크 줄이 없는 축
            """)
            findings: list[dt.Finding] = dt.check_findings(dt.TreeReader().read(trunk))

        messages: list[str] = [finding.message for finding in findings if finding.code == "front-matter"]
        self.assertEqual(len(messages), 3)
        self.assertTrue(any("description" in message for message in messages))
        self.assertTrue(any("root is C" in message for message in messages))
        self.assertTrue(any("no link line" in message for message in messages))

    def test_an_undecided_decision_waiting_on_a_withdrawn_one_is_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path: Path = write_tree(Path(folder), "tree.md", """
                - A [settled] 축
                  - A.1 [withdrawn] 철회한 결정
                  - A.2 [blocked] 철회한 결정을 기다리는 결정
                    Prerequisite: A.1 철회한 결정
                  - A.3 [open] 철회한 결정을 기다린다고 적힌 열린 결정
                    Prerequisite: A.1 철회한 결정
                  - A.4 [settled] 철회 전에 이미 정한 결정
                    Prerequisite: A.1 철회한 결정
            """)
            findings: list[dt.Finding] = dt.check_findings(dt.TreeReader().read(path))

        self.assertEqual(
            [(finding.severity, finding.code, finding.location.line_number) for finding in findings],
            [(dt.Severity.ERROR, "withdrawn-prerequisite", 4), (dt.Severity.ERROR, "withdrawn-prerequisite", 6)],
        )
        self.assertTrue(findings[0].message.startswith("A.2 waits on A.1, which is withdrawn"))

    def test_a_link_to_a_split_file_that_does_not_exist_is_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            trunk: Path = write_tree(Path(folder), "pay-decision-tree.md", """
                - A [settled] 축
                  - A.1 [open] 남아 있는 결정

                [[pay-decision-tree.B]]

                - C [open] 다른 축
                  자세한 내용은 [환불 계산](pay-decision-tree/pay-decision-tree.C.1.md)에 있다.
                  회의록 [[pay-notes]]와 [안내서](docs/guide.md)는 이 트리의 분할 파일이 아니다.
            """)
            findings: list[dt.Finding] = dt.check_findings(dt.TreeReader().read(trunk))

        self.assertEqual(
            [(finding.severity, finding.code, finding.location.line_number) for finding in findings],
            [(dt.Severity.ERROR, "missing-split-file", 4), (dt.Severity.ERROR, "missing-split-file", 7)],
        )
        self.assertIn("pay-decision-tree.B", findings[0].message)
        self.assertIn("pay-decision-tree.C.1", findings[1].message)

    def test_a_constraint_from_a_missing_or_withdrawn_decision_is_a_warning(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path: Path = write_tree(Path(folder), "tree.md", """
                ## Constraints

                - 출시 목표일을 정하지 않는다 (A.1)
                - 환불 계좌를 받지 않는다 (환불 계좌 결정 A.2).
                - 서브에이전트를 쓰지 않는다 (Q.7)
                - 어느 결정에서 왔는지 적지 않은 조건

                ## Decision tree

                - A [settled] 축
                  - A.1 [settled] 출시 목표일
                  - A.2 [withdrawn] 환불 계좌
            """)
            findings: list[dt.Finding] = dt.check_findings(dt.TreeReader().read(path))
            exit_code: int = run_main(["check", str(path)])[0]

        self.assertEqual(
            [(finding.severity, finding.code, finding.location.line_number) for finding in findings],
            [(dt.Severity.WARNING, "constraint-source", 4), (dt.Severity.WARNING, "constraint-source", 5)],
        )
        self.assertIn("A.2, which is withdrawn", findings[0].message)
        self.assertIn("Q.7, but no such decision exists", findings[1].message)
        self.assertEqual(exit_code, 0)

    def test_a_tier_line_takes_core_or_general(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path: Path = write_tree(Path(folder), "tree.md", """
                - A [settled] 핵심 축
                  Tier: core
                - B [open] 일반 축
                  Tier: general
                - C [open] 등급을 잘못 적은 축
                  Tier: important
                - D [open] 등급을 적지 않은 축
            """)
            tree: dt.DecisionTree = dt.TreeReader().read(path)
            findings: list[dt.Finding] = dt.check_findings(tree)

        self.assertEqual([tier.value for tier in tree.find("A").tier_lines], ["core"])
        self.assertEqual(
            [(finding.severity, finding.code, finding.location.line_number) for finding in findings],
            [(dt.Severity.ERROR, "unknown-tier", 6)],
        )
        self.assertIn("C has tier 'important'; use one of core, general", findings[0].message)


class ImpactTest(unittest.TestCase):
    def test_prerequisite_reference_is_found(self) -> None:
        tree: dt.DecisionTree = read_fixture("library-loans.md")

        impact: dt.Impact = dt.find_impact(tree, tree.find("C.1"))

        self.assertEqual([(entry.node.node_id, entry.reasons) for entry in impact.entries], [("B.2", ["prerequisite"])])

    def test_mentions_respect_id_boundaries_and_skip_the_session_log(self) -> None:
        tree: dt.DecisionTree = read_fixture("library-loans.md")

        impact: dt.Impact = dt.find_impact(tree, tree.find("A.1"))

        self.assertEqual([(entry.node.node_id, entry.reasons) for entry in impact.entries], [("C.1", ["mention"])])
        self.assertEqual([location.line_number for location in impact.constraint_mentions], [9])
        self.assertEqual(impact.interview_state_mentions, [])

    def test_mentions_in_the_interview_state_section_are_listed_apart_from_constraints(self) -> None:
        tree: dt.DecisionTree = read_fixture("library-loans.md")

        impact: dt.Impact = dt.find_impact(tree, tree.find("B.3"))
        output: str = run_main(["impact", str(FIXTURES / "library-loans.md"), "B.3"])[1]

        self.assertEqual(impact.constraint_mentions, [])
        self.assertEqual([location.line_number for location in impact.interview_state_mentions], [14])
        self.assertIn("Interview state mentions it at library-loans.md:14", output)

    def test_impact_json_names_the_two_sections_separately(self) -> None:
        payload: dict[str, object] = json.loads(run_main(["impact", str(FIXTURES / "library-loans.md"), "A.1", "--json"])[1])

        self.assertEqual(payload["constraint_mentions"], ["library-loans.md:9"])
        self.assertEqual(payload["interview_state_mentions"], [])

    def test_descendants_are_listed(self) -> None:
        tree: dt.DecisionTree = read_fixture("library-loans.md")

        impact: dt.Impact = dt.find_impact(tree, tree.find("B.3"))

        self.assertEqual([(entry.node.node_id, entry.reasons) for entry in impact.entries], [("B.3.1", ["descendant"])])

    def test_unknown_decision_is_a_usage_error(self) -> None:
        exit_code: int
        error_output: str
        exit_code, _, error_output = run_main(["impact", str(FIXTURES / "library-loans.md"), "Q.7"])

        self.assertEqual(exit_code, 2)
        self.assertIn("no decision Q.7", error_output)

    def test_missing_tree_file_is_a_read_error(self) -> None:
        exit_code: int = run_main(["map", str(FIXTURES / "no-such-tree.md")])[0]

        self.assertEqual(exit_code, 2)


class ShowTest(unittest.TestCase):
    def test_show_prints_the_decisions_own_text_and_only_the_labels_of_its_children(self) -> None:
        output: str = run_main(["show", str(FIXTURES / "library-loans.md"), "B.3"])[1]

        self.assertIn("B.3 [open] 연장 신청 마감", output)
        self.assertIn("Recommendation (2026-10-03): 반납일 하루 전까지 받는다.", output)
        self.assertIn("B.3.1 [open] 마감 알림 시점", output)
        self.assertNotIn("A.1.2 같은 하위 번호는 아직 없다.", output)

    def test_show_names_the_line_down_from_the_axis(self) -> None:
        output: str = run_main(["show", str(FIXTURES / "library-loans.md"), "B.3.1"])[1]

        self.assertIn("path: B [settled] 연장 규칙 > B.3 [open] 연장 신청 마감", output)

    def test_show_json_carries_the_body_without_indentation_or_surrounding_blank_lines(self) -> None:
        payload: dict[str, object] = json.loads(run_main(["show", str(FIXTURES / "library-loans.md"), "B.3", "--json"])[1])

        self.assertEqual(payload["id"], "B.3")
        self.assertEqual(payload["path"], ["B"])
        self.assertEqual(payload["body"], ["Recommendation (2026-10-03): 반납일 하루 전까지 받는다.", "B.1의 두 번 제한과 함께 안내한다."])
        self.assertEqual([child["id"] for child in payload["children"]], ["B.3.1"])

    def test_show_leaves_out_lines_that_sit_outside_the_decision(self) -> None:
        payload: dict[str, object] = json.loads(
            run_main(["show", str(FIXTURES / "split/orders-decision-tree.md"), "B.1", "--json"])[1]
        )

        self.assertEqual(payload["body"], ["User decision (2026-10-05, as recommended): 결제 취소 API를 바로 부른다."])

    def test_show_reads_a_decision_kept_in_a_split_file(self) -> None:
        payload: dict[str, object] = json.loads(
            run_main(["show", str(FIXTURES / "split/orders-decision-tree.md"), "B.2.1", "--json"])[1]
        )

        self.assertEqual(payload["path"], ["B", "B.2"])
        self.assertEqual(payload["body"], [])

    def test_show_of_an_unknown_decision_is_a_usage_error(self) -> None:
        exit_code: int
        error_output: str
        exit_code, _, error_output = run_main(["show", str(FIXTURES / "library-loans.md"), "Q.7"])

        self.assertEqual(exit_code, 2)
        self.assertIn("no decision Q.7", error_output)


if __name__ == "__main__":
    unittest.main()
