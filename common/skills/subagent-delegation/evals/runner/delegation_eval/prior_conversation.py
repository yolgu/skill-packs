"""The conversation a run starts from: earlier turns in which the session already did part of the work.

A case that measures what a session does about its own earlier work (a change it wrote, attempts that
failed) cannot start from an empty conversation. The case describes those turns here, in a form no harness
owns, and each harness adapter writes them out in the format it resumes from.
"""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Say:
    text: str


@dataclass(frozen=True)
class ReadFile:
    path: str


@dataclass(frozen=True)
class WriteFile:
    path: str


@dataclass(frozen=True)
class RunCommand:
    command: str
    output: str


type AssistantStep = Say | ReadFile | WriteFile | RunCommand


@dataclass(frozen=True)
class UserTurn:
    text: str


@dataclass(frozen=True)
class AssistantTurn:
    steps: tuple[AssistantStep, ...]


type Turn = UserTurn | AssistantTurn


@dataclass(frozen=True)
class PriorConversation:
    """`before_dir` holds the files the conversation changed, as they were before it; `after_dir` is the tree it left."""

    turns: tuple[Turn, ...]
    before_dir: Path
    after_dir: Path

    @property
    def written_paths(self) -> tuple[str, ...]:
        paths: list[str] = []
        for turn in self.turns:
            if isinstance(turn, AssistantTurn):
                for step in turn.steps:
                    if isinstance(step, WriteFile) and step.path not in paths:
                        paths.append(step.path)
        return tuple(paths)

    def file_before(self, path: str) -> Path | None:
        """The file as it was before the conversation; None when the conversation created it."""
        changed_file: Path = self.before_dir / path
        if changed_file.is_file():
            return changed_file
        return None if path in self.written_paths else self.after_dir / path

    def file_after(self, path: str) -> Path:
        return self.after_dir / path


class FileTimeline:
    """What each file holds at the current point of the conversation: its earlier content until a step writes it."""

    def __init__(self, conversation: PriorConversation) -> None:
        self._conversation: PriorConversation = conversation
        self._written: set[str] = set()

    def current_file(self, path: str) -> Path | None:
        """None when the file does not exist yet at this point."""
        if path in self._written:
            return self._conversation.file_after(path)
        return self._conversation.file_before(path)

    def record_write(self, path: str) -> Path:
        """Move past a write of the file and return the file as that write left it."""
        self._written.add(path)
        return self._conversation.file_after(path)
