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
                    RunCommand(command="cat README.md", output="A tiny project."),
                    Say(text="README를 고쳤습니다."),
                )),
            ),
        )
        self.assertEqual(conversation.written_paths, ("README.md", "notes/plan.md"))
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
