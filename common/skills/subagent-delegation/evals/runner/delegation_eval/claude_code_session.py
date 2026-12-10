"""Writes the session file Claude Code resumes a run from; the only module that knows that file's shape.

The shape was read off a session file the pinned version wrote, then cut down to what a resume needs:
the user and assistant messages, each naming the record before it as its parent. A session lives at
`<configuration folder>/projects/<work folder path, every non-alphanumeric character as '-'>/<session ID>.jsonl`.
A file reduced this way was resumed by the real CLI before this module was written.
"""

import json
import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from delegation_eval.prior_conversation import (
    AssistantStep,
    AssistantTurn,
    EditFile,
    FileTimeline,
    PriorConversation,
    PriorConversationError,
    ReadFile,
    RunCommand,
    Say,
    UserTurn,
    WriteFile,
)
from delegation_eval.workspace import RunWorkspace

PROJECTS_DIR_NAME: str = "projects"
NO_USAGE: dict[str, int] = {
    "input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0,
}


def install_prior_conversation(
    conversation: PriorConversation, workspace: RunWorkspace, model: str, harness_version: str, now: datetime
) -> str:
    """Put the conversation where `--resume` finds it and return the session ID to resume."""
    tree_dir: Path = workspace.tree_dir.resolve()
    session_id: str = str(uuid.uuid4())
    session: _SessionFile = _SessionFile(session_id=session_id, tree_dir=tree_dir, model=model, harness_version=harness_version)
    timeline: FileTimeline = FileTimeline(conversation)
    for turn in conversation.turns:
        if isinstance(turn, UserTurn):
            session.add_user(turn.text)
        else:
            _add_assistant_turn(session, turn, timeline, tree_dir)
    session_file: Path = workspace.config_dir / PROJECTS_DIR_NAME / project_folder_name(tree_dir) / f"{session_id}.jsonl"
    session_file.parent.mkdir(parents=True)
    session_file.write_text(session.text(ended_at=now), encoding="utf-8")
    return session_id


def project_folder_name(tree_dir: Path) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", str(tree_dir))


def _add_assistant_turn(session: "_SessionFile", turn: AssistantTurn, timeline: FileTimeline, tree_dir: Path) -> None:
    """Text that comes before a tool call shares its message; the turn's last text closes the turn."""
    leading_text: list[dict[str, object]] = []
    for step in turn.steps:
        if isinstance(step, Say):
            leading_text = [{"type": "text", "text": step.text}]
            continue
        tool_name, tool_input, tool_result = _tool_exchange(step, timeline, tree_dir)
        tool_use_id: str = session.next_tool_use_id()
        session.add_assistant(
            [*leading_text, {"type": "tool_use", "id": tool_use_id, "name": tool_name, "input": tool_input}], "tool_use"
        )
        session.add_user([{"type": "tool_result", "tool_use_id": tool_use_id, "content": tool_result}])
        leading_text = []
    if not leading_text:
        raise PriorConversationError("an assistant turn must end with text")
    session.add_assistant(leading_text, "end_turn")


def _tool_exchange(step: AssistantStep, timeline: FileTimeline, tree_dir: Path) -> tuple[str, dict[str, object], str]:
    """The tool name, its input, and the result text, in the wording the CLI's own tools use."""
    match step:
        case ReadFile(path=path):
            return "Read", {"file_path": str(tree_dir / path)}, _numbered_lines(timeline.text_read(step))
        case WriteFile(path=path):
            existed: bool = timeline.current_text(path) is not None
            content: str = timeline.apply_write(step)
            outcome: str = (
                f"The file {tree_dir / path} has been updated successfully." if existed
                else f"File created successfully at: {tree_dir / path}"
            )
            return "Write", {"file_path": str(tree_dir / path), "content": content}, outcome
        case EditFile(path=path, old=old, new=new):
            timeline.apply_edit(step)
            edit_input: dict[str, object] = {"file_path": str(tree_dir / path), "old_string": old, "new_string": new}
            return "Edit", edit_input, f"The file {tree_dir / path} has been updated successfully."
        case RunCommand(command=command, output=output):
            timeline.apply_command(step)
            return "Bash", {"command": command}, output
        case _:
            raise PriorConversationError(f"not a tool step: {step}")


def _numbered_lines(text: str) -> str:
    return "\n".join(f"{number}\t{line}" for number, line in enumerate(text.split("\n"), start=1))


class _SessionFile:
    """Collects records in order; each one names the record before it as its parent."""

    def __init__(self, session_id: str, tree_dir: Path, model: str, harness_version: str) -> None:
        self._session_id: str = session_id
        self._tree_dir: Path = tree_dir
        self._model: str = model
        self._harness_version: str = harness_version
        self._records: list[dict[str, object]] = []
        self._tool_use_count: int = 0

    def next_tool_use_id(self) -> str:
        self._tool_use_count += 1
        return f"toolu_prior{self._tool_use_count:04}"

    def add_user(self, content: str | list[dict[str, object]]) -> None:
        self._append({"type": "user", "message": {"role": "user", "content": content}})

    def add_assistant(self, content: list[dict[str, object]], stop_reason: str) -> None:
        message: dict[str, object] = {
            "model": self._model, "id": f"msg_prior{len(self._records):04}", "type": "message", "role": "assistant",
            "content": content, "stop_reason": stop_reason, "stop_sequence": None, "usage": NO_USAGE,
        }
        self._append({"type": "assistant", "message": message})

    def text(self, ended_at: datetime) -> str:
        """One record a second, the last one just before `ended_at`, so the resume follows a fresh conversation."""
        started_at: datetime = ended_at - timedelta(seconds=len(self._records))
        lines: list[str] = []
        for index, record in enumerate(self._records):
            timestamp: str = (started_at + timedelta(seconds=index)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            lines.append(json.dumps({**record, "timestamp": timestamp}, ensure_ascii=False))
        return "".join(f"{line}\n" for line in lines)

    def _append(self, body: dict[str, object]) -> None:
        record: dict[str, object] = {
            "parentUuid": self._records[-1]["uuid"] if self._records else None,
            "isSidechain": False,
            **body,
            "uuid": str(uuid.uuid4()),
            "userType": "external",
            "cwd": str(self._tree_dir),
            "sessionId": self._session_id,
            "version": self._harness_version,
            "gitBranch": "HEAD",
        }
        self._records.append(record)
