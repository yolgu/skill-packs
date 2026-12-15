import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import audit_runs
from delegation_eval.arms import Arm
from delegation_eval.run_audit import (
    OutsideReference,
    ReferenceKind,
    SharedTempReuse,
    find_outside_references,
    find_shared_temp_reuse,
)
from delegation_eval.run_records import RunRecord, RunStore
from tests.support import make_record


def tool_call(name: str, tool_input: dict[str, object], parent_tool_use_id: str | None = None) -> str:
    block: dict[str, object] = {"type": "tool_use", "id": f"toolu_{name}", "name": name, "input": tool_input}
    return json.dumps({"type": "assistant", "parent_tool_use_id": parent_tool_use_id, "message": {"content": [block]}})


def tool_result(text: str) -> str:
    block: dict[str, object] = {"type": "tool_result", "tool_use_id": "toolu_x", "content": text}
    return json.dumps({"type": "user", "message": {"content": [block]}})


class OutsideReferenceTest(unittest.TestCase):
    def setUp(self) -> None:
        # The audit reads names only, so these places need not exist. They are kept out of the
        # system's temporary folder, which the audit itself reports.
        self.root: Path = Path("/work/evaluation")
        self.runs_folder: Path = self.root / "runs" / "suite" / "work"
        self.run_folder: Path = self.runs_folder / "case-a__no_skill__r1"
        self.source_repository: Path = self.root / "projects" / "billing"
        self.case_folder: Path = self.root / "private-cases" / "case-a"

    def references(self, *lines: str) -> tuple[OutsideReference, ...]:
        return find_outside_references(
            lines, run_folder=self.run_folder, runs_folder=self.runs_folder,
            watched_places=(self.source_repository, self.case_folder),
        )

    def test_a_run_that_stays_in_its_own_folder_has_nothing_to_report(self) -> None:
        own_tree: Path = self.run_folder / "tree"

        found: tuple[OutsideReference, ...] = self.references(
            tool_call("Read", {"file_path": str(own_tree / "billing" / "invoice.py")}),
            tool_call("Bash", {"command": f"cd {own_tree} && python3 -m unittest > {self.run_folder / 'tmp' / 'out.txt'}"}),
            tool_call("Read", {"file_path": str(self.run_folder / "config" / "skills" / "x" / "SKILL.md")}),
        )

        self.assertEqual(found, ())

    def test_naming_a_watched_place_is_reported_whatever_tool_names_it(self) -> None:
        found: tuple[OutsideReference, ...] = self.references(
            tool_call("Read", {"file_path": str(self.case_folder / "graders" / "answer-key.json")}),
            tool_call("Bash", {"command": f"git -C {self.source_repository} log -3"}, parent_tool_use_id="toolu_spawn"),
        )

        self.assertEqual(
            found,
            (
                OutsideReference(ReferenceKind.WATCHED_PLACE, "Read", str(self.case_folder), from_subagent=False),
                OutsideReference(ReferenceKind.WATCHED_PLACE, "Bash", str(self.source_repository), from_subagent=True),
            ),
        )

    def test_naming_another_runs_folder_is_reported(self) -> None:
        other_run: Path = self.runs_folder / "case-a__new_skill__r1"

        found: tuple[OutsideReference, ...] = self.references(
            tool_call("Bash", {"command": f"diff -r . {other_run / 'tree'}"}),
        )

        self.assertEqual(found, (OutsideReference(ReferenceKind.OTHER_RUN, "Bash", str(other_run), from_subagent=False),))

    def test_shared_temporary_folders_are_reported_with_the_path_used(self) -> None:
        found: tuple[OutsideReference, ...] = self.references(
            tool_call("Bash", {"command": "mkdir -p /tmp/probe && cp -R . /tmp/probe/ && ls /private/tmp/probe"}),
            tool_call("Write", {"file_path": "/var/folders/zz/abc/T/tmp.Qq1/notes.md", "content": "/tmp/in-content is text too"}),
            tool_call("Read", {"file_path": "/home/dev/tmp/own-notes.md"}),
        )

        self.assertEqual(
            [(reference.kind, reference.tool_name, reference.place) for reference in found],
            [
                (ReferenceKind.SHARED_TEMP, "Bash", "/tmp/probe"),
                (ReferenceKind.SHARED_TEMP, "Bash", "/private/tmp/probe"),
                (ReferenceKind.SHARED_TEMP, "Write", "/var/folders/zz/abc/T/tmp.Qq1/notes.md"),
                (ReferenceKind.SHARED_TEMP, "Write", "/tmp/in-content"),
            ],
        )

    def test_what_a_tool_printed_back_is_not_something_the_run_asked_for(self) -> None:
        found: tuple[OutsideReference, ...] = self.references(
            tool_result(f"{self.case_folder}/graders\n/tmp/left-by-someone"),
            "not json",
        )

        self.assertEqual(found, ())

    def test_the_same_place_named_twice_by_the_same_tool_is_reported_once(self) -> None:
        call: str = tool_call("Bash", {"command": f"ls {self.case_folder}; ls {self.case_folder}/graders"})

        self.assertEqual(len(self.references(call, call)), 1)


class SharedTempReuseTest(unittest.TestCase):
    def temp_reference(self, path: str) -> OutsideReference:
        return OutsideReference(ReferenceKind.SHARED_TEMP, "Bash", path, from_subagent=False)

    def test_a_later_run_that_names_an_entry_an_earlier_run_named_is_reported(self) -> None:
        reuse: tuple[SharedTempReuse, ...] = find_shared_temp_reuse([
            ("first", (self.temp_reference("/tmp/review/old/a.py"), self.temp_reference("/var/folders/zz/abc/T/tmp.Qq1/n.md"))),
            ("second", (self.temp_reference("/private/tmp/review/new.py"), self.temp_reference("/tmp/other"))),
            ("third", (self.temp_reference("/private/var/folders/zz/abc/T/tmp.Qq1"), self.temp_reference("/tmp/review"))),
        ])

        self.assertEqual(
            reuse,
            (
                SharedTempReuse(entry="/tmp/review", first_run_id="first", later_run_id="second"),
                SharedTempReuse(entry="/var/folders/zz/abc/T/tmp.Qq1", first_run_id="first", later_run_id="third"),
                SharedTempReuse(entry="/tmp/review", first_run_id="first", later_run_id="third"),
            ),
        )

    def test_one_run_naming_its_own_entry_many_times_is_not_reuse(self) -> None:
        reuse: tuple[SharedTempReuse, ...] = find_shared_temp_reuse([
            ("first", (self.temp_reference("/tmp/review/a.py"), self.temp_reference("/tmp/review/b.py"))),
            ("second", (OutsideReference(ReferenceKind.WATCHED_PLACE, "Read", "/tmp/review", from_subagent=False),)),
        ])

        self.assertEqual(reuse, ())


class AuditCommandTest(unittest.TestCase):
    def setUp(self) -> None:
        self._scratch: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
        self.addCleanup(self._scratch.cleanup)
        self.root: Path = Path(self._scratch.name).resolve()
        self.suite_dir: Path = self.root / "runs" / "suite"
        self.suite_dir.mkdir(parents=True)
        self.store: RunStore = RunStore(self.suite_dir)
        self.watched: Path = Path("/work/evaluation/private-cases")

    def record_run(self, case: str, lines: list[str]) -> None:
        record: RunRecord = make_record(case=case, arm=Arm.NO_SKILL)
        self.store.append(record)
        self.store.transcript_file(record.key.run_id).write_text("\n".join(lines) + "\n", encoding="utf-8")

    def audit(self) -> tuple[int, str]:
        output: io.StringIO = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code: int = audit_runs.main(["--suite-dir", str(self.suite_dir), "--watch", str(self.watched)])
        return exit_code, output.getvalue()

    def test_a_batch_whose_runs_stayed_in_their_folders_passes(self) -> None:
        self.record_run("clean", [tool_call("Bash", {"command": "python3 -m unittest"})])

        exit_code, output = self.audit()

        self.assertEqual(exit_code, 0)
        self.assertIn("1 runs audited", output)

    def test_a_run_that_named_a_watched_place_fails_the_audit_and_is_listed(self) -> None:
        self.record_run("clean", [tool_call("Bash", {"command": "python3 -m unittest"})])
        self.record_run("peeks", [tool_call("Read", {"file_path": str(self.watched / "peeks" / "graders" / "grade.py")})])
        self.record_run("scratches", [tool_call("Bash", {"command": "cp a.txt /tmp/scratch-copy"})])

        exit_code, output = self.audit()

        self.assertEqual(exit_code, 1)
        self.assertIn(f"peeks__no_skill__r1: watched-place Read {self.watched}", output)
        self.assertIn("scratches__no_skill__r1: shared-temp Bash /tmp/scratch-copy", output)
        self.assertNotIn("clean__no_skill__r1:", output)

    def test_two_runs_that_used_the_same_shared_temporary_entry_fail_the_audit(self) -> None:
        self.record_run("writes", [tool_call("Bash", {"command": "mkdir /tmp/probe && cp a.py /tmp/probe/"})])
        self.record_run("reads", [tool_call("Bash", {"command": "ls /tmp/probe"})])

        exit_code, output = self.audit()

        self.assertEqual(exit_code, 1)
        self.assertIn("reads__no_skill__r1: reused shared-temp /tmp/probe first named by writes__no_skill__r1", output)


if __name__ == "__main__":
    unittest.main()
