import json
import re
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from delegation_eval.claude_code_session import install_prior_conversation
from delegation_eval.prior_conversation import PriorConversation
from delegation_eval.workspace import RunWorkspace
from tests.support import SESSION_MODEL, make_case, make_debugging_conversation, make_prior_conversation

RESUMED_AT: datetime = datetime(2026, 12, 9, 6, 0, 0, tzinfo=timezone.utc)
HARNESS_VERSION: str = "2.1.335"


class InstalledPriorConversationTest(unittest.TestCase):
    """The conversation in `make_prior_conversation`: read README, rewrite it, create a plan, run a command, read again."""

    def setUp(self) -> None:
        self._scratch: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
        self.addCleanup(self._scratch.cleanup)
        root: Path = Path(self._scratch.name).resolve()
        conversation: PriorConversation = make_prior_conversation(make_case(root / "cases", "rewrite", "noop").directory)
        self.workspace: RunWorkspace = RunWorkspace(
            root=root / "run", tree_dir=root / "run" / "tree", config_dir=root / "run" / "config",
            temp_dir=root / "run" / "tmp", start_tree_id="", evaluated_skill_id=None,
        )
        self.session_id: str = install_prior_conversation(
            conversation, self.workspace, model=SESSION_MODEL, harness_version=HARNESS_VERSION, now=RESUMED_AT
        )
        session_files: list[Path] = list(self.workspace.config_dir.glob("projects/*/*.jsonl"))
        self.assertEqual(len(session_files), 1)
        self.session_file: Path = session_files[0]
        self.records: list[dict] = [
            json.loads(line) for line in self.session_file.read_text(encoding="utf-8").splitlines()
        ]

    def blocks(self, block_type: str) -> list[dict]:
        return [
            block
            for record in self.records
            if isinstance(record["message"]["content"], list)
            for block in record["message"]["content"]
            if block["type"] == block_type
        ]

    def test_the_file_is_named_for_the_session_under_the_work_folders_project_name(self) -> None:
        project_name: str = self.session_file.parent.name

        self.assertEqual(self.session_file.stem, self.session_id)
        self.assertEqual(project_name, re.sub(r"[^A-Za-z0-9]", "-", str(self.workspace.tree_dir)))
        self.assertNotIn("/", project_name)

    def test_every_record_belongs_to_the_session_and_follows_the_one_before(self) -> None:
        self.assertIsNone(self.records[0]["parentUuid"])
        for earlier, later in zip(self.records, self.records[1:]):
            self.assertEqual(later["parentUuid"], earlier["uuid"])
        for record in self.records:
            self.assertEqual(
                (record["sessionId"], record["cwd"], record["version"]),
                (self.session_id, str(self.workspace.tree_dir), HARNESS_VERSION),
            )

    def test_the_conversation_alternates_and_ends_with_the_assistants_closing_text(self) -> None:
        roles: list[str] = [record["message"]["role"] for record in self.records]
        last_message: dict = self.records[-1]["message"]

        self.assertEqual(self.records[0]["message"], {"role": "user", "content": "README를 고쳐 주세요."})
        self.assertEqual(roles, ["user", "assistant"] * (len(self.records) // 2))
        self.assertEqual(last_message["content"], [{"type": "text", "text": "README를 고쳤습니다."}])
        self.assertEqual((last_message["stop_reason"], last_message["model"]), ("end_turn", SESSION_MODEL))

    def test_text_before_a_tool_call_shares_its_message(self) -> None:
        first_reply: list[dict] = self.records[1]["message"]["content"]

        self.assertEqual([block["type"] for block in first_reply], ["text", "tool_use"])
        self.assertEqual(first_reply[0]["text"], "먼저 읽겠습니다.")
        self.assertEqual(self.records[1]["message"]["stop_reason"], "tool_use")

    def test_every_tool_call_is_answered_by_its_own_result(self) -> None:
        call_ids: list[str] = [block["id"] for block in self.blocks("tool_use")]
        result_ids: list[str] = [block["tool_use_id"] for block in self.blocks("tool_result")]

        self.assertEqual([block["name"] for block in self.blocks("tool_use")], ["Read", "Write", "Write", "Bash", "Read"])
        self.assertEqual(call_ids, result_ids)
        self.assertEqual(len(set(call_ids)), 5)

    def test_a_read_shows_the_file_as_it_was_at_that_point_of_the_conversation(self) -> None:
        results: list[str] = [block["content"] for block in self.blocks("tool_result")]

        self.assertEqual(results[0], "1\tAn older project.\n2\t")
        self.assertEqual(results[4], "1\tA tiny project.\n2\t")

    def test_a_write_carries_what_the_tree_holds_and_says_whether_the_file_existed(self) -> None:
        writes: list[dict] = [block["input"] for block in self.blocks("tool_use") if block["name"] == "Write"]
        results: list[str] = [block["content"] for block in self.blocks("tool_result")]
        tree_dir: Path = self.workspace.tree_dir

        self.assertEqual(writes[0], {"file_path": str(tree_dir / "README.md"), "content": "A tiny project.\n"})
        self.assertEqual(writes[1], {"file_path": str(tree_dir / "notes" / "plan.md"), "content": "Plan.\n"})
        self.assertEqual(results[1], f"The file {tree_dir / 'README.md'} has been updated successfully.")
        self.assertEqual(results[2], f"File created successfully at: {tree_dir / 'notes' / 'plan.md'}")

    def test_a_command_keeps_its_recorded_output(self) -> None:
        command: dict = next(block for block in self.blocks("tool_use") if block["name"] == "Bash")

        self.assertEqual(command["input"], {"command": "cat README.md"})
        self.assertEqual(self.blocks("tool_result")[3]["content"], "A tiny project.")

    def test_the_records_end_just_before_the_run_resumes(self) -> None:
        timestamps: list[str] = [record["timestamp"] for record in self.records]

        self.assertEqual(timestamps, sorted(timestamps))
        self.assertEqual(timestamps[-1], "2026-12-09T05:59:59.000Z")


class InstalledDebuggingConversationTest(unittest.TestCase):
    """The conversation in `make_debugging_conversation`: an edit that is undone, a log a command left, an edit that stays."""

    def setUp(self) -> None:
        self._scratch: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
        self.addCleanup(self._scratch.cleanup)
        root: Path = Path(self._scratch.name).resolve()
        conversation: PriorConversation = make_debugging_conversation(make_case(root / "cases", "debug", "noop").directory)
        self.workspace: RunWorkspace = RunWorkspace(
            root=root / "run", tree_dir=root / "run" / "tree", config_dir=root / "run" / "config",
            temp_dir=root / "run" / "tmp", start_tree_id="", evaluated_skill_id=None,
        )
        install_prior_conversation(conversation, self.workspace, model=SESSION_MODEL, harness_version=HARNESS_VERSION, now=RESUMED_AT)
        session_file: Path = next(self.workspace.config_dir.glob("projects/*/*.jsonl"))
        records: list[dict] = [json.loads(line) for line in session_file.read_text(encoding="utf-8").splitlines()]
        blocks: list[dict] = [
            block for record in records if isinstance(record["message"]["content"], list) for block in record["message"]["content"]
        ]
        self.calls: list[dict] = [block for block in blocks if block["type"] == "tool_use"]
        self.results: list[str] = [block["content"] for block in blocks if block["type"] == "tool_result"]

    def test_an_edit_names_the_text_it_replaced(self) -> None:
        config_path: str = str(self.workspace.tree_dir / "config.ini")

        self.assertEqual([call["name"] for call in self.calls], ["Read", "Edit", "Bash", "Read", "Edit", "Edit", "Read"])
        self.assertEqual(
            self.calls[1]["input"], {"file_path": config_path, "old_string": "retries = 3", "new_string": "retries = 9"}
        )
        self.assertEqual(self.results[1], f"The file {config_path} has been updated successfully.")

    def test_reads_follow_the_file_through_edits_that_were_undone(self) -> None:
        self.assertEqual(self.results[0], "1\tmode = slow\n2\tretries = 3\n3\t")
        self.assertEqual(self.results[6], "1\tmode = fast\n2\tretries = 3\n3\t")

    def test_a_file_a_command_created_can_be_read_afterwards(self) -> None:
        self.assertEqual(self.calls[2]["input"], {"command": "make check > logs/run.log"})
        self.assertEqual(self.results[3], "1\tok\n2\t")


if __name__ == "__main__":
    unittest.main()
