import importlib.util
import tempfile
import unittest
from pathlib import Path

YAML_IS_AVAILABLE: bool = importlib.util.find_spec("yaml") is not None

PROMPT: str = """---
tags: [subagent-delegation]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Bash, Agent]
---

이 테스트가 왜 실패하는지 찾아서 고쳐 주세요.
"""
CASE_YAML: str = 'schema_version: "1.1"\nname: {name}\nexpected_outcome: |\n  The failing test passes.\n'
EVAL_YAML: str = "kind: stall\ndelegation_expectation: worthwhile\ntier1: true\nmax_cost_usd: 8.0\nfixture_skills: []\n"


CONVERSATION_YAML: str = """turns:
  - user: |
      README를 고쳐 주세요.
  - assistant:
      - say: 먼저 읽겠습니다.
      - read: README.md
      - write: README.md
      - write: notes/plan.md
      - run:
          command: cat README.md
          output: |
            A tiny project.
      - say: README를 고쳤습니다.
"""


DEBUGGING_YAML: str = """turns:
  - user: 느린 원인을 찾아 주세요.
  - assistant:
      - say: 설정부터 보겠습니다.
      - read: config.ini
      - edit:
          path: config.ini
          old: "retries = 3"
          new: "retries = 9"
      - run:
          command: make check > logs/run.log
          output: ""
          creates: [logs/run.log]
      - read: logs/run.log
      - edit:
          path: config.ini
          old: "retries = 9"
          new: "retries = 3"
      - edit:
          path: config.ini
          old: "mode = slow"
          new: "mode = fast"
      - say: mode를 fast로 바꿨습니다.
"""


def write_case_with_debugging(root: Path, name: str, conversation_yaml: str = DEBUGGING_YAML) -> Path:
    """A case whose earlier turns tried one setting, undid it, changed another, and left a log behind."""
    case_dir: Path = write_case(root, name)
    (case_dir / "files" / "config.ini").write_text("mode = fast\nretries = 3\n", encoding="utf-8")
    (case_dir / "files" / "logs").mkdir()
    (case_dir / "files" / "logs" / "run.log").write_text("ok\n", encoding="utf-8")
    (case_dir / "prior-conversation" / "before").mkdir(parents=True)
    (case_dir / "prior-conversation" / "before" / "config.ini").write_text("mode = slow\nretries = 3\n", encoding="utf-8")
    (case_dir / "prior-conversation" / "conversation.yaml").write_text(conversation_yaml, encoding="utf-8")
    return case_dir


def write_case_with_conversation(root: Path, name: str, conversation_yaml: str = CONVERSATION_YAML) -> Path:
    """A case whose earlier turns rewrote README.md (an earlier version is kept) and created notes/plan.md."""
    case_dir: Path = write_case(root, name)
    (case_dir / "files" / "README.md").write_text("A tiny project.\n", encoding="utf-8")
    (case_dir / "files" / "notes").mkdir()
    (case_dir / "files" / "notes" / "plan.md").write_text("Plan.\n", encoding="utf-8")
    (case_dir / "prior-conversation" / "before").mkdir(parents=True)
    (case_dir / "prior-conversation" / "before" / "README.md").write_text("An older project.\n", encoding="utf-8")
    (case_dir / "prior-conversation" / "conversation.yaml").write_text(conversation_yaml, encoding="utf-8")
    return case_dir


def write_case(root: Path, name: str = "sample-case", prompt: str = PROMPT, eval_yaml: str = EVAL_YAML) -> Path:
    case_dir: Path = root / name
    (case_dir / "files").mkdir(parents=True)
    (case_dir / "prompt.md").write_text(prompt, encoding="utf-8")
    (case_dir / "case.yaml").write_text(CASE_YAML.format(name=name), encoding="utf-8")
    (case_dir / "eval.yaml").write_text(eval_yaml, encoding="utf-8")
    return case_dir


@unittest.skipUnless(YAML_IS_AVAILABLE, "PyYAML is not installed; install runner/requirements.txt to run the case loader tests")
class CaseLoaderTest(unittest.TestCase):
    def setUp(self) -> None:
        self._scratch: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
        self.addCleanup(self._scratch.cleanup)
        self.root: Path = Path(self._scratch.name).resolve()

    def test_reads_limits_from_the_prompt_settings_and_the_rest_from_eval_yaml(self) -> None:
        from delegation_eval.case_loader import load_case
        from delegation_eval.cases import CaseKind, DelegationExpectation, EvalCase

        case: EvalCase = load_case(write_case(self.root))

        self.assertEqual(case.name, "sample-case")
        self.assertEqual(case.prompt, "이 테스트가 왜 실패하는지 찾아서 고쳐 주세요.")
        self.assertEqual(case.allowed_tools, ("Read", "Bash", "Agent"))
        self.assertEqual((case.limits.max_turns, case.limits.timeout_seconds, case.limits.max_cost_usd), (30, 600, 8.0))
        self.assertEqual((case.kind, case.delegation_expectation, case.in_tier1), (CaseKind.STALL, DelegationExpectation.WORTHWHILE, True))
        self.assertEqual(case.files_dir, self.root / "sample-case" / "files")

    def test_resolves_a_fixture_skill_and_requires_its_template_file(self) -> None:
        from delegation_eval.case_loader import CaseFormatError, load_case

        eval_yaml: str = EVAL_YAML.replace(
            "fixture_skills: []", "fixture_skills:\n  - template_dir: skill-templates/coordinator\n    skill_name: coordinator"
        )
        case_dir: Path = write_case(self.root, eval_yaml=eval_yaml)
        with self.assertRaises(CaseFormatError):
            load_case(case_dir)

        (case_dir / "skill-templates" / "coordinator").mkdir(parents=True)
        (case_dir / "skill-templates" / "coordinator" / "SKILL.template.md").write_text("# Coordinator\n", encoding="utf-8")
        self.assertEqual(load_case(case_dir).fixture_skills[0].skill_name, "coordinator")

    def test_reads_the_tools_a_case_needs_from_this_machine(self) -> None:
        from delegation_eval.case_loader import load_case
        from delegation_eval.cases import NO_EXTRA_ENVIRONMENT, EvalCase

        tools_dir: Path = self.root / "envs" / "sample" / "bin"
        tools_dir.mkdir(parents=True)
        eval_yaml: str = EVAL_YAML + f"environment:\n  path:\n    - {tools_dir}\n  variables:\n    JAVA_HOME: /opt/jdk-17\n"

        case: EvalCase = load_case(write_case(self.root, eval_yaml=eval_yaml))

        self.assertEqual(case.environment.path_entries, (tools_dir,))
        self.assertEqual(case.environment.variables, {"JAVA_HOME": "/opt/jdk-17"})
        self.assertEqual(load_case(write_case(self.root, "needs-nothing")).environment, NO_EXTRA_ENVIRONMENT)

    def test_rejects_an_environment_that_could_not_be_applied_as_written(self) -> None:
        from delegation_eval.case_loader import CaseFormatError, load_case

        tools_dir: Path = self.root / "tools"
        tools_dir.mkdir()
        broken: dict[str, str] = {
            "relative path entry": "environment:\n  path: [envs/sample/bin]\n",
            "missing path entry": f"environment:\n  path: [{self.root / 'absent'}]\n",
            "path is not a list": f"environment:\n  path: {tools_dir}\n",
            "search path set as a variable": "environment:\n  variables:\n    PATH: /opt/bin\n",
            "variable value is not text": "environment:\n  variables:\n    RETRIES: 3\n",
            "variables is not a mapping": "environment:\n  variables: [JAVA_HOME]\n",
            "unknown environment key": "environment:\n  shell: zsh\n",
            "environment is not a mapping": "environment: none\n",
        }

        for index, (reason, environment_yaml) in enumerate(broken.items()):
            with self.subTest(reason=reason):
                with self.assertRaises(CaseFormatError):
                    load_case(write_case(self.root, f"broken-{index}", eval_yaml=EVAL_YAML + environment_yaml))

    def test_rejects_folders_that_break_the_layout(self) -> None:
        from delegation_eval.case_loader import CaseFormatError, load_case

        broken: dict[str, Path] = {
            "unknown eval key": write_case(self.root, "unknown-key", eval_yaml=EVAL_YAML + "grader: x\n"),
            "unknown prompt setting": write_case(self.root, "unknown-setting", prompt=PROMPT.replace("max_turns: 30", "max_turns: 30\nmodel: opus")),
            "bad kind": write_case(self.root, "bad-kind", eval_yaml=EVAL_YAML.replace("kind: stall", "kind: puzzle")),
            "no request text": write_case(self.root, "no-request", prompt=PROMPT.split("이 테스트")[0]),
            "no settings block": write_case(self.root, "no-settings", prompt="그냥 요청문\n"),
        }
        name_mismatch: Path = write_case(self.root, "name-mismatch")
        (name_mismatch / "case.yaml").write_text(CASE_YAML.format(name="other-name"), encoding="utf-8")
        broken["name mismatch"] = name_mismatch

        for reason, case_dir in broken.items():
            with self.subTest(reason=reason):
                with self.assertRaises(CaseFormatError):
                    load_case(case_dir)

    def test_a_case_without_the_folder_starts_from_an_empty_conversation(self) -> None:
        from delegation_eval.case_loader import load_case

        self.assertIsNone(load_case(write_case(self.root)).prior_conversation)

    def test_reads_the_earlier_turns_and_where_the_earlier_files_are(self) -> None:
        from delegation_eval.case_loader import load_case
        from delegation_eval.prior_conversation import (
            AssistantTurn, PriorConversation, ReadFile, RunCommand, Say, UserTurn, WriteFile,
        )

        case_dir: Path = write_case_with_conversation(self.root, "resumed")
        conversation: PriorConversation | None = load_case(case_dir).prior_conversation

        assert conversation is not None
        self.assertEqual(
            conversation.turns,
            (
                UserTurn(text="README를 고쳐 주세요."),
                AssistantTurn(steps=(
                    Say(text="먼저 읽겠습니다."),
                    ReadFile(path="README.md"),
                    WriteFile(path="README.md"),
                    WriteFile(path="notes/plan.md"),
                    RunCommand(command="cat README.md", output="A tiny project.", created_paths=()),
                    Say(text="README를 고쳤습니다."),
                )),
            ),
        )
        self.assertEqual(conversation.changed_paths, ("README.md", "notes/plan.md"))
        self.assertEqual(conversation.file_before("README.md"), case_dir / "prior-conversation" / "before" / "README.md")
        self.assertIsNone(conversation.file_before("notes/plan.md"))
        self.assertEqual(conversation.file_after("notes/plan.md"), case_dir / "files" / "notes" / "plan.md")

    def test_rejects_a_conversation_a_run_could_not_resume_as_written(self) -> None:
        from delegation_eval.case_loader import CaseFormatError, load_case

        broken_yaml: dict[str, str] = {
            "starts with the assistant": CONVERSATION_YAML.replace("  - user: |\n      README를 고쳐 주세요.\n", ""),
            "ends with the user": CONVERSATION_YAML + "  - user: 하나 더 부탁드립니다.\n",
            "assistant turn does not end with text": CONVERSATION_YAML.replace("      - say: README를 고쳤습니다.\n", ""),
            "text follows text": CONVERSATION_YAML.replace("      - read: README.md\n", "      - say: 그리고 읽겠습니다.\n"),
            "reads a file before creating it": CONVERSATION_YAML.replace("      - read: README.md\n", "      - read: notes/plan.md\n"),
            "writes a file the case does not have": CONVERSATION_YAML.replace("write: notes/plan.md", "write: notes/missing.md"),
            "path leaves the work tree": CONVERSATION_YAML.replace("read: README.md", "read: ../README.md"),
            "unknown step": CONVERSATION_YAML.replace("      - read: README.md\n", "      - delete: README.md\n"),
            "unknown top-level key": CONVERSATION_YAML + "model: opus\n",
            "command without its output": CONVERSATION_YAML.replace("          output: |\n            A tiny project.\n", ""),
        }
        broken: dict[str, Path] = {
            reason: write_case_with_conversation(self.root, f"broken-{index}", conversation_yaml)
            for index, (reason, conversation_yaml) in enumerate(broken_yaml.items())
        }
        unowned_version: Path = write_case_with_conversation(self.root, "unowned-version")
        (unowned_version / "prior-conversation" / "before" / "CHANGELOG.md").write_text("Old.\n", encoding="utf-8")
        broken["an earlier version no step writes"] = unowned_version

        for reason, case_dir in broken.items():
            with self.subTest(reason=reason):
                with self.assertRaises(CaseFormatError):
                    load_case(case_dir)

    def test_reads_edits_and_the_files_a_command_created(self) -> None:
        from delegation_eval.case_loader import load_case
        from delegation_eval.prior_conversation import AssistantTurn, EditFile, PriorConversation, RunCommand

        conversation: PriorConversation | None = load_case(write_case_with_debugging(self.root, "debugged")).prior_conversation

        assert conversation is not None
        turn: object = conversation.turns[1]
        assert isinstance(turn, AssistantTurn)
        self.assertEqual(turn.steps[2], EditFile(path="config.ini", old="retries = 3", new="retries = 9"))
        self.assertEqual(turn.steps[3], RunCommand(command="make check > logs/run.log", output="", created_paths=("logs/run.log",)))
        self.assertEqual(conversation.changed_paths, ("config.ini", "logs/run.log"))
        self.assertIsNone(conversation.file_before("logs/run.log"))

    def test_rejects_edits_that_do_not_lead_to_the_case_files(self) -> None:
        from delegation_eval.case_loader import CaseFormatError, load_case

        undo: str = '      - edit:\n          path: config.ini\n          old: "retries = 9"\n          new: "retries = 3"\n'
        broken_yaml: dict[str, str] = {
            "an attempt that is never undone": DEBUGGING_YAML.replace(undo, ""),
            "text to replace is not in the file": DEBUGGING_YAML.replace('old: "mode = slow"', 'old: "mode = slowest"'),
            "text to replace occurs twice": DEBUGGING_YAML.replace('old: "mode = slow"', 'old: " = "'),
            "edit changes nothing": DEBUGGING_YAML.replace('new: "mode = fast"', 'new: "mode = slow"'),
            "edit without its new text": DEBUGGING_YAML.replace('          new: "mode = fast"\n', ""),
            "edit of a file that does not exist yet": DEBUGGING_YAML.replace("path: config.ini\n          old: \"mode = slow\"", "path: missing.ini\n          old: \"mode = slow\""),
            "command creates a file the case does not have": DEBUGGING_YAML.replace("creates: [logs/run.log]", "creates: [logs/other.log]"),
            "created files are not a list": DEBUGGING_YAML.replace("creates: [logs/run.log]", "creates: logs/run.log"),
        }

        for index, (reason, conversation_yaml) in enumerate(broken_yaml.items()):
            with self.subTest(reason=reason):
                with self.assertRaises(CaseFormatError):
                    load_case(write_case_with_debugging(self.root, f"broken-debug-{index}", conversation_yaml))

    def test_merges_several_folders_and_refuses_a_repeated_case_name(self) -> None:
        from delegation_eval.case_loader import CaseFormatError, discover_cases

        write_case(self.root / "public", "alpha")
        write_case(self.root / "private", "beta")
        self.assertEqual([case.name for case in discover_cases([self.root / "public", self.root / "private"])], ["alpha", "beta"])

        write_case(self.root / "private", "alpha")
        with self.assertRaises(CaseFormatError):
            discover_cases([self.root / "public", self.root / "private"])


if __name__ == "__main__":
    unittest.main()
