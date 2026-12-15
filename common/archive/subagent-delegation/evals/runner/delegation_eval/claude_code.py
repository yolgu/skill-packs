"""Starts the pinned Claude Code CLI for one headless run.

Only flags confirmed in the CLI reference are used. The run reads the user's
configuration (it is not a `--bare` run), takes it from the run's own copy through
`CLAUDE_CONFIG_DIR`, never prompts for permission, and attaches to no MCP server.
"""

import os
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from delegation_eval.arms import Arm
from delegation_eval.cases import NO_EXTRA_ENVIRONMENT, CaseEnvironment, RunLimits
from delegation_eval.claude_code_session import install_prior_conversation
from delegation_eval.prior_conversation import PriorConversation
from delegation_eval.workspace import RunWorkspace

HARNESS_NAME: str = "claude-code"
PINNED_VERSION: str = "2.1.335"
PRICE_BASIS: str = "claude-code-list-price"
PERMISSION_MODE: str = "dontAsk"
DELEGATION_TOOL_NAME: str = "Agent"
VERSION_TIMEOUT_SECONDS: int = 30
OWNER_ONLY_MASK: int = 0o077
INHERITED_ENVIRONMENT_NAMES: tuple[str, ...] = (
    "PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "LC_ALL", "LC_CTYPE", "TERM",
)


class HarnessSetupError(Exception):
    """The CLI or its credentials are not in the state the evaluation requires."""


@dataclass(frozen=True)
class RunRequest:
    prompt: str
    limits: RunLimits
    allowed_tools: tuple[str, ...]
    arm: Arm
    resume_session_id: str | None = None


@dataclass(frozen=True)
class ClaudeCodeHarness:
    executable: Path
    token_file: Path
    model: str
    effort: str

    def verify_version(self) -> None:
        """Refuse to run on any version but the pinned one: baselines are only comparable within a version."""
        completed: subprocess.CompletedProcess[str] = subprocess.run(
            [str(self.executable), "--version"],
            capture_output=True, text=True, timeout=VERSION_TIMEOUT_SECONDS, check=False,
            env=self._base_environment(NO_EXTRA_ENVIRONMENT),
        )
        reported: str = completed.stdout.strip()
        if completed.returncode != 0 or PINNED_VERSION not in reported.split():
            raise HarnessSetupError(
                f"expected Claude Code {PINNED_VERSION}, but '{self.executable} --version' reported: {reported or completed.stderr.strip()}"
            )

    def command(self, request: RunRequest) -> list[str]:
        allowed_tools: list[str] = [
            tool for tool in request.allowed_tools if request.arm.allows_delegation or tool != DELEGATION_TOOL_NAME
        ]
        command: list[str] = [
            str(self.executable),
            "--print", request.prompt,
            "--output-format", "stream-json",
            "--verbose",
            "--forward-subagent-text",
            "--model", self.model,
            "--effort", self.effort,
            "--max-turns", str(request.limits.max_turns),
            "--max-budget-usd", str(request.limits.max_cost_usd),
            "--permission-mode", PERMISSION_MODE,
            "--strict-mcp-config",
        ]
        if request.resume_session_id is not None:
            command.extend(["--resume", request.resume_session_id])
        command.extend(["--allowedTools", *allowed_tools])
        if not request.arm.allows_delegation:
            command.extend(["--disallowedTools", DELEGATION_TOOL_NAME])
        return command

    def install_prior_conversation(self, conversation: PriorConversation, workspace: RunWorkspace) -> str:
        """Give the run the case's earlier turns; returns the session ID the run must resume."""
        return install_prior_conversation(
            conversation, workspace, model=self.model, harness_version=PINNED_VERSION, now=datetime.now(timezone.utc)
        )

    def environment(self, workspace: RunWorkspace, case_environment: CaseEnvironment) -> dict[str, str]:
        """Only named variables pass through, so a run cannot inherit the launching session's state.

        The case's own tools are added to those, and what pins the run to its own folders, its
        login and its version is set last, so nothing a case names can replace it.
        """
        environment: dict[str, str] = self._base_environment(case_environment)
        environment["CLAUDE_CONFIG_DIR"] = str(workspace.config_dir)
        environment["CLAUDE_CODE_OAUTH_TOKEN"] = self._read_token()
        environment["TMPDIR"] = str(workspace.temp_dir)
        return environment

    def _base_environment(self, case_environment: CaseEnvironment) -> dict[str, str]:
        inherited: dict[str, str] = {
            name: os.environ[name] for name in INHERITED_ENVIRONMENT_NAMES if name in os.environ
        }
        environment: dict[str, str] = case_environment.applied_to(inherited)
        environment["DISABLE_AUTOUPDATER"] = "1"
        # Printing mode stops subagents still running ten minutes after the parent's last turn and ends the
        # session there. An interactive session has no such cut, and the run's own time limit already bounds it.
        environment["CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS"] = "0"
        return environment

    def _read_token(self) -> str:
        if not self.token_file.is_file():
            raise HarnessSetupError(f"token file not found: {self.token_file}")
        if self.token_file.stat().st_mode & OWNER_ONLY_MASK:
            raise HarnessSetupError(f"token file must be readable by its owner only (mode 600): {self.token_file}")
        token: str = self.token_file.read_text(encoding="utf-8").strip()
        if not token:
            raise HarnessSetupError(f"token file is empty: {self.token_file}")
        return token
