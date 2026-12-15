import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from delegation_eval.arms import Arm
from delegation_eval.cases import NO_EXTRA_ENVIRONMENT, CaseEnvironment, RunLimits
from delegation_eval.claude_code import ClaudeCodeHarness, HarnessSetupError, RunRequest
from delegation_eval.workspace import RunWorkspace
from tests.support import make_harness

LIMITS: RunLimits = RunLimits(max_turns=30, timeout_seconds=600, max_cost_usd=5.0)
TOOLS: tuple[str, ...] = ("Read", "Bash", "Agent")


class ClaudeCodeHarnessTest(unittest.TestCase):
    def setUp(self) -> None:
        self._scratch: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
        self.addCleanup(self._scratch.cleanup)
        self.root: Path = Path(self._scratch.name).resolve()
        self.harness: ClaudeCodeHarness = make_harness(self.root)
        self.workspace: RunWorkspace = RunWorkspace(
            root=self.root, tree_dir=self.root / "tree", config_dir=self.root / "config", temp_dir=self.root / "tmp",
            start_tree_id="", evaluated_skill_id=None,
        )

    def test_the_command_carries_the_request_limits_and_runs_without_prompts_or_servers(self) -> None:
        command: list[str] = self.harness.command(RunRequest(prompt="고쳐 주세요", limits=LIMITS, allowed_tools=TOOLS, arm=Arm.NEW_SKILL))

        self.assertEqual(command[1:3], ["--print", "고쳐 주세요"])
        for flag, value in (
            ("--output-format", "stream-json"), ("--model", "claude-opus-5-5"), ("--effort", "xhigh"),
            ("--max-turns", "30"), ("--max-budget-usd", "5.0"), ("--permission-mode", "dontAsk"),
        ):
            self.assertEqual(command[command.index(flag) + 1], value)
        self.assertIn("--verbose", command)
        self.assertIn("--strict-mcp-config", command)
        self.assertNotIn("--bare", command)
        self.assertEqual(command[command.index("--allowedTools") + 1:], list(TOOLS))

    def test_a_session_to_resume_is_named_ahead_of_the_tool_list(self) -> None:
        command: list[str] = self.harness.command(
            RunRequest(prompt="p", limits=LIMITS, allowed_tools=TOOLS, arm=Arm.NEW_SKILL, resume_session_id="session-1")
        )

        self.assertEqual(command[command.index("--resume") + 1], "session-1")
        self.assertEqual(command[command.index("--allowedTools") + 1:], list(TOOLS))
        self.assertNotIn("--resume", self.harness.command(RunRequest(prompt="p", limits=LIMITS, allowed_tools=TOOLS, arm=Arm.NEW_SKILL)))

    def test_the_single_agent_arm_removes_the_delegation_tool(self) -> None:
        command: list[str] = self.harness.command(RunRequest(prompt="p", limits=LIMITS, allowed_tools=TOOLS, arm=Arm.NO_DELEGATION))

        allowed: list[str] = command[command.index("--allowedTools") + 1:command.index("--disallowedTools")]
        self.assertEqual(allowed, ["Read", "Bash"])
        self.assertEqual(command[command.index("--disallowedTools") + 1:], ["Agent"])

    def test_the_environment_passes_only_named_variables_and_pins_the_run_to_its_own_folders(self) -> None:
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SUBAGENT_MODEL": "haiku", "CLAUDECODE": "1"}):
            environment: dict[str, str] = self.harness.environment(self.workspace, NO_EXTRA_ENVIRONMENT)

        self.assertNotIn("CLAUDE_CODE_SUBAGENT_MODEL", environment)
        self.assertNotIn("CLAUDECODE", environment)
        self.assertEqual(environment["CLAUDE_CONFIG_DIR"], str(self.workspace.config_dir))
        self.assertEqual(environment["TMPDIR"], str(self.workspace.temp_dir))
        self.assertEqual(environment["DISABLE_AUTOUPDATER"], "1")
        self.assertEqual(environment["CLAUDE_CODE_OAUTH_TOKEN"], "test-token")
        self.assertEqual(environment["PATH"], os.environ["PATH"])

    def test_the_session_waits_for_its_subagents_instead_of_stopping_them_after_ten_minutes(self) -> None:
        environment: dict[str, str] = self.harness.environment(self.workspace, NO_EXTRA_ENVIRONMENT)

        self.assertEqual(environment["CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS"], "0")

    def test_a_case_adds_its_own_tools_but_cannot_replace_what_pins_the_run(self) -> None:
        case_environment: CaseEnvironment = CaseEnvironment(
            path_entries=(Path("/opt/case/bin"),),
            variables={
                "JAVA_HOME": "/opt/jdk-17", "CLAUDE_CONFIG_DIR": "/elsewhere", "CLAUDE_CODE_OAUTH_TOKEN": "other",
                "TMPDIR": "/elsewhere/tmp", "DISABLE_AUTOUPDATER": "0",
            },
        )

        environment: dict[str, str] = self.harness.environment(self.workspace, case_environment)

        self.assertEqual(environment["PATH"], os.pathsep.join(["/opt/case/bin", os.environ["PATH"]]))
        self.assertEqual(environment["JAVA_HOME"], "/opt/jdk-17")
        self.assertEqual(environment["CLAUDE_CONFIG_DIR"], str(self.workspace.config_dir))
        self.assertEqual(environment["CLAUDE_CODE_OAUTH_TOKEN"], "test-token")
        self.assertEqual(environment["TMPDIR"], str(self.workspace.temp_dir))
        self.assertEqual(environment["DISABLE_AUTOUPDATER"], "1")

    def test_a_token_file_others_can_read_is_refused(self) -> None:
        os.chmod(self.harness.token_file, 0o644)

        with self.assertRaises(HarnessSetupError):
            self.harness.environment(self.workspace, NO_EXTRA_ENVIRONMENT)

    def test_the_pinned_version_is_accepted_and_any_other_is_refused(self) -> None:
        self.harness.verify_version()

        other_version: Path = self.root / "claude-other"
        other_version.write_text("#!/bin/sh\necho '2.1.400 (Claude Code)'\n", encoding="utf-8")
        os.chmod(other_version, 0o755)
        newer: ClaudeCodeHarness = ClaudeCodeHarness(
            executable=other_version, token_file=self.harness.token_file, model="m", effort="xhigh"
        )
        with self.assertRaises(HarnessSetupError):
            newer.verify_version()


if __name__ == "__main__":
    unittest.main()
