"""Behavior of tree_edit.py: the edits of one reply land together or not at all, then the tree is checked."""

from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
import textwrap
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SCRIPTS_DIR: Path = Path(__file__).resolve().parent.parent
FIXTURES: Path = Path(__file__).resolve().parent / "fixtures"
sys.path.insert(0, str(SCRIPTS_DIR))

import tree_edit as te  # noqa: E402  (the script lives one folder up and is not a package)

TREE: str = textwrap.dedent("""
    # 좌석 예약 결정 트리

    ## Interview state

    - Position: A
    - Last question: A.1

    ## Decision tree

    - A [settled] 예약 단위
      User decision (2026-11-01): 좌석 단위로 예약한다.

      - A.1 [open] 예약 유지 시간
        Recommendation (2026-11-02): 10분 동안 잡아 둔다.

    ## Session log

    - 2026-11-02: A.1을 제시했다.
""").lstrip("\n")


class EditRun:
    """One run of tree_edit.py against a tree written into a temporary folder."""

    def __init__(self, folder: Path, tree_text: str, edits: object) -> None:
        self.tree_file: Path = folder / "seats-decision-tree.md"
        self.tree_file.write_text(tree_text, encoding="utf-8")
        self.edits_file: Path = folder / "edits.json"
        self.edits_file.write_text(json.dumps(edits, ensure_ascii=False), encoding="utf-8")
        self.exit_code: int = -1
        self.output: str = ""
        self.error_output: str = ""

    def run(self, extra_arguments: list[str] | None = None) -> EditRun:
        self.exit_code, self.output, self.error_output = run_main(
            [str(self.tree_file), str(self.edits_file), *(extra_arguments or [])]
        )
        return self

    def tree_text(self) -> str:
        return self.tree_file.read_text(encoding="utf-8")


def run_main(arguments: list[str]) -> tuple[int, str, str]:
    stdout: io.StringIO = io.StringIO()
    stderr: io.StringIO = io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        exit_code: int = te.main(arguments)
    return exit_code, stdout.getvalue(), stderr.getvalue()


class ApplyingTest(unittest.TestCase):
    def test_edits_of_one_reply_are_applied_and_the_tree_is_checked(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            run: EditRun = EditRun(Path(folder), TREE, [
                {"replace": "- A.1 [open] 예약 유지 시간", "with": "- A.1 [settled] 예약 유지 시간"},
                {"after": "    Recommendation (2026-11-02): 10분 동안 잡아 둔다.\n", "add": "    User decision (2026-11-03, as recommended): 10분.\n"},
                {"replace": "- Last question: A.1", "with": "- Last question: 없음"},
                {"record": "- 2026-11-03: A.1을 정했다."},
            ]).run()
            edited: str = run.tree_text()

        self.assertEqual(run.exit_code, 0)
        self.assertIn("applied 4 edit(s)", run.output)
        self.assertIn("0 error(s)", run.output)
        self.assertIn("  - A.1 [settled] 예약 유지 시간\n    Recommendation (2026-11-02): 10분 동안 잡아 둔다.\n    User decision (2026-11-03, as recommended): 10분.\n", edited)
        self.assertIn("- Last question: 없음\n", edited)
        self.assertTrue(edited.endswith("- 2026-11-02: A.1을 제시했다.\n- 2026-11-03: A.1을 정했다.\n"))

    def test_a_later_edit_sees_the_result_of_an_earlier_one(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            run: EditRun = EditRun(Path(folder), TREE, [
                {"replace": "10분 동안", "with": "15분 동안"},
                {"after": "15분 동안 잡아 둔다.", "add": " 결제 화면에 남은 시간을 보여 준다."},
            ]).run()
            edited: str = run.tree_text()

        self.assertEqual(run.exit_code, 0)
        self.assertIn("Recommendation (2026-11-02): 15분 동안 잡아 둔다. 결제 화면에 남은 시간을 보여 준다.\n", edited)

    def test_record_lands_at_the_end_of_the_session_log_when_another_section_follows(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            run: EditRun = EditRun(Path(folder), TREE + "\n## 부록\n\n- 참고 자료\n", [
                {"record": "- 2026-11-03: A.1을 다시 제시했다."},
            ]).run()
            edited: str = run.tree_text()

        self.assertEqual(run.exit_code, 0)
        self.assertIn("- 2026-11-02: A.1을 제시했다.\n- 2026-11-03: A.1을 다시 제시했다.\n\n## 부록\n", edited)

    def test_record_starts_an_empty_session_log_after_a_blank_line(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            run: EditRun = EditRun(Path(folder), "- A [open] 축\n\n## Session log\n", [
                {"record": "- 2026-11-03: 트리를 만들었다."},
            ]).run()
            edited: str = run.tree_text()

        self.assertEqual(run.exit_code, 0)
        self.assertEqual(edited, "- A [open] 축\n\n## Session log\n\n- 2026-11-03: 트리를 만들었다.\n")

    def test_backup_dir_receives_the_file_as_it_was(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            backup_dir: Path = Path(folder) / "backups"
            run: EditRun = EditRun(Path(folder), TREE, [
                {"replace": "10분 동안", "with": "15분 동안"},
            ]).run(["--backup-dir", str(backup_dir)])
            backups: list[Path] = sorted(backup_dir.iterdir())
            backup_text: str = backups[0].read_text(encoding="utf-8") if backups else ""

        self.assertEqual(run.exit_code, 0)
        self.assertEqual(len(backups), 1)
        self.assertEqual(backup_text, TREE)
        self.assertIn(backups[0].name, run.output)

    def test_line_endings_and_bytes_outside_the_edits_are_kept(self) -> None:
        windows_tree: str = TREE.replace("\n", "\r\n")
        with tempfile.TemporaryDirectory() as folder:
            run: EditRun = EditRun(Path(folder), "", [{"replace": "10분 동안", "with": "15분 동안"}])
            run.tree_file.write_bytes(windows_tree.encode("utf-8"))
            run.run()
            edited: bytes = run.tree_file.read_bytes()

        self.assertEqual(run.exit_code, 0)
        self.assertEqual(edited, windows_tree.replace("10분 동안", "15분 동안").encode("utf-8"))


class RejectingTest(unittest.TestCase):
    def test_an_edit_that_matches_nothing_leaves_the_file_as_it_was(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            run: EditRun = EditRun(Path(folder), TREE, [
                {"replace": "10분 동안", "with": "15분 동안"},
                {"replace": "트리에 없는 문장", "with": "무엇이든"},
            ]).run()
            unchanged: str = run.tree_text()

        self.assertEqual(run.exit_code, 2)
        self.assertEqual(unchanged, TREE)
        self.assertIn("edit 2", run.error_output)
        self.assertIn("found it 0 time(s)", run.error_output)

    def test_an_edit_that_matches_more_than_once_leaves_the_file_as_it_was(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            run: EditRun = EditRun(Path(folder), TREE, [
                {"after": "A.1", "add": " (다시 봄)"},
            ]).run()
            unchanged: str = run.tree_text()

        self.assertEqual(run.exit_code, 2)
        self.assertEqual(unchanged, TREE)
        self.assertIn("edit 1", run.error_output)
        self.assertIn("found it 3 time(s)", run.error_output)

    def test_record_needs_exactly_one_session_log_section(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            run: EditRun = EditRun(Path(folder), "- A [open] 축\n", [
                {"record": "- 2026-11-03: 기록할 곳이 없다."},
            ]).run()
            unchanged: str = run.tree_text()

        self.assertEqual(run.exit_code, 2)
        self.assertEqual(unchanged, "- A [open] 축\n")
        self.assertIn("Session log", run.error_output)

    def test_malformed_edits_are_rejected_before_anything_is_written(self) -> None:
        malformed: dict[str, object] = {
            "not a list": {"replace": "10분 동안", "with": "15분 동안"},
            "empty list": [],
            "unknown keys": [{"replace": "10분 동안", "to": "15분 동안"}],
            "value that is not text": [{"replace": "10분 동안", "with": 15}],
            "empty text to find": [{"replace": "", "with": "15분 동안"}],
        }
        for name, edits in malformed.items():
            with self.subTest(edits=name), tempfile.TemporaryDirectory() as folder:
                run: EditRun = EditRun(Path(folder), TREE, edits).run()

                self.assertEqual(run.exit_code, 2)
                self.assertEqual(run.tree_text(), TREE)
                self.assertIn("nothing was written", run.error_output)

    def test_an_edits_file_that_is_not_json_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            run: EditRun = EditRun(Path(folder), TREE, [])
            run.edits_file.write_text("{replace: 10분}", encoding="utf-8")
            run.run()
            unchanged: str = run.tree_text()

        self.assertEqual(run.exit_code, 2)
        self.assertEqual(unchanged, TREE)

    def test_a_missing_tree_file_is_a_read_error(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            run: EditRun = EditRun(Path(folder), TREE, [{"replace": "10분 동안", "with": "15분 동안"}])
            run.tree_file.unlink()
            run.run()

        self.assertEqual(run.exit_code, 2)
        self.assertIn("nothing was written", run.error_output)


class CheckingTest(unittest.TestCase):
    def test_structural_errors_after_the_edit_are_reported_with_exit_code_one(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            run: EditRun = EditRun(Path(folder), TREE, [
                {"replace": "- A.1 [open] 예약 유지 시간", "with": "- A.1 [done] 예약 유지 시간"},
            ]).run()
            edited: str = run.tree_text()

        self.assertEqual(run.exit_code, 1)
        self.assertIn("- A.1 [done] 예약 유지 시간", edited)
        self.assertIn("unknown-status", run.output)

    def test_a_split_file_is_checked_from_its_trunk(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            shutil.copytree(FIXTURES / "split", Path(folder) / "split")
            split_file: Path = Path(folder) / "split" / "orders-decision-tree" / "orders-decision-tree.B.2.md"
            edits_file: Path = Path(folder) / "edits.json"
            edits_file.write_text(json.dumps([
                {"replace": "- B.2 [open] 부분 취소 금액 계산", "with": "- B.2 [settled] 부분 취소 금액 계산"},
            ], ensure_ascii=False), encoding="utf-8")

            exit_code: int
            output: str
            exit_code, output, _ = run_main([str(split_file), str(edits_file)])

        self.assertEqual(exit_code, 1)
        self.assertIn("C is blocked but every prerequisite is settled", output)

    def test_trunk_of_a_trunk_is_the_file_itself(self) -> None:
        trunk: Path = FIXTURES / "split" / "orders-decision-tree.md"
        split_file: Path = FIXTURES / "split" / "orders-decision-tree" / "orders-decision-tree.B.md"

        self.assertEqual(te.trunk_of(trunk.resolve()), trunk.resolve())
        self.assertEqual(te.trunk_of(split_file.resolve()), trunk.resolve())


if __name__ == "__main__":
    unittest.main()
