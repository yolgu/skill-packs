"""The conversation a run starts from: earlier turns in which the session already did part of the work.

A case that measures what a session does about its own earlier work (a change it wrote, attempts that
failed) cannot start from an empty conversation. The case describes those turns here, in a form no harness
owns, and each harness adapter writes them out in the format it resumes from.
"""

from dataclasses import dataclass
from pathlib import Path


class PriorConversationError(Exception):
    """The steps do not fit the files: a step touches text that is not there, or the result is not the case's tree."""


@dataclass(frozen=True)
class Say:
    text: str


@dataclass(frozen=True)
class ReadFile:
    path: str


@dataclass(frozen=True)
class WriteFile:
    """A whole-file write. What it wrote is the file as the case's tree holds it."""

    path: str


@dataclass(frozen=True)
class EditFile:
    """One replacement inside a file. An attempt that was later undone is an edit and its reverse."""

    path: str
    old: str
    new: str


@dataclass(frozen=True)
class RunCommand:
    """`created_paths` are files the command left in the tree, such as a log it was redirected into."""

    command: str
    output: str
    created_paths: tuple[str, ...]


type AssistantStep = Say | ReadFile | WriteFile | EditFile | RunCommand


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
    def steps(self) -> tuple[AssistantStep, ...]:
        return tuple(step for turn in self.turns if isinstance(turn, AssistantTurn) for step in turn.steps)

    @property
    def changed_paths(self) -> tuple[str, ...]:
        """Every file the conversation wrote, edited, or had a command create, in the order first touched."""
        paths: list[str] = []
        for step in self.steps:
            touched: tuple[str, ...] = ()
            if isinstance(step, (WriteFile, EditFile)):
                touched = (step.path,)
            elif isinstance(step, RunCommand):
                touched = step.created_paths
            paths.extend(path for path in touched if path not in paths)
        return tuple(paths)

    def file_before(self, path: str) -> Path | None:
        """The file as it was before the conversation; None when the conversation created it."""
        changed_file: Path = self.before_dir / path
        if changed_file.is_file():
            return changed_file
        return None if path in self.changed_paths else self.after_dir / path

    def file_after(self, path: str) -> Path:
        return self.after_dir / path


class FileTimeline:
    """The text each file holds at the current point of the conversation.

    A file starts as it was before the conversation and changes as the steps are applied in order.
    When every step has been applied, each file must read as the case's tree holds it.
    """

    def __init__(self, conversation: PriorConversation) -> None:
        self._conversation: PriorConversation = conversation
        self._changed_texts: dict[str, str] = {}

    def current_text(self, path: str) -> str | None:
        """None when the file does not exist at this point."""
        if path in self._changed_texts:
            return self._changed_texts[path]
        file_before: Path | None = self._conversation.file_before(path)
        if file_before is None or not file_before.is_file():
            return None
        return file_before.read_text(encoding="utf-8")

    def text_read(self, step: ReadFile) -> str:
        text: str | None = self.current_text(step.path)
        if text is None:
            raise PriorConversationError(f"'{step.path}' is read before it exists")
        return text

    def apply_write(self, step: WriteFile) -> str:
        """Returns what the write put in the file."""
        return self._take_final_text(step.path, "written")

    def apply_edit(self, step: EditFile) -> None:
        text: str | None = self.current_text(step.path)
        if text is None:
            raise PriorConversationError(f"'{step.path}' is edited before it exists")
        occurrences: int = text.count(step.old)
        if occurrences != 1:
            raise PriorConversationError(
                f"'{step.path}': the text an edit replaces must occur exactly once at that point, found {occurrences} times: {step.old[:60]!r}"
            )
        self._changed_texts[step.path] = text.replace(step.old, step.new)

    def apply_command(self, step: RunCommand) -> None:
        for path in step.created_paths:
            self._take_final_text(path, "created by a command")

    def require_final_tree(self) -> None:
        """After the last step the files must be exactly what the run finds in its tree."""
        for path, text in self._changed_texts.items():
            if text != self._conversation.file_after(path).read_text(encoding="utf-8"):
                raise PriorConversationError(f"'{path}' does not end as the case files hold it; an edit is missing or not undone")

    def _take_final_text(self, path: str, how: str) -> str:
        file_after: Path = self._conversation.file_after(path)
        if not file_after.is_file():
            raise PriorConversationError(f"'{path}' is {how} but is not in the case files")
        text: str = file_after.read_text(encoding="utf-8")
        self._changed_texts[path] = text
        return text
