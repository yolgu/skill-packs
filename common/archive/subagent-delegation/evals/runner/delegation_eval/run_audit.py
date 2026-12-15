"""Finds the places outside its own folder that a run's tool calls named.

A run is graded on the assumption that it saw only the folder it was given. On this machine the
answer to a past task also exists elsewhere (the repository its snapshot came from, the case's
grading folder), other runs of the same batch sit beside it, and a shared temporary folder can
carry files from one run to the next. Each batch is therefore audited for tool calls that name
such places.

Only what the run asked for is read: the inputs of tool calls, from the main conversation and
from subagents. A place a tool merely printed back is not an access. A path the run reached with
`..` from its work folder is not seen; this audit reads names, not the file system.
"""

import json
import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

SHARED_TEMP_PATH: re.Pattern[str] = re.compile(r"(?<![\w.-])((?:/private)?/(?:tmp|var/folders)/[^\s\"'`;|&()<>,]*)")
# The entry a path belongs to: the first name under /tmp, or under a per-user temporary folder.
SHARED_TEMP_ENTRY: re.Pattern[str] = re.compile(r"^(?:/private)?(/tmp/[^/]+|/var/folders/[^/]+/[^/]+/T/[^/]+)")


class ReferenceKind(StrEnum):
    WATCHED_PLACE = "watched-place"
    OTHER_RUN = "other-run"
    SHARED_TEMP = "shared-temp"

    @property
    def breaks_isolation(self) -> bool:
        """A shared temporary folder is a risk to look at; the other two mean the run's result cannot be trusted."""
        return self is not ReferenceKind.SHARED_TEMP


@dataclass(frozen=True)
class OutsideReference:
    kind: ReferenceKind
    tool_name: str
    place: str
    from_subagent: bool


def find_outside_references(
    transcript_lines: Iterable[str], run_folder: Path, runs_folder: Path, watched_places: Sequence[Path]
) -> tuple[OutsideReference, ...]:
    """Every outside place the run's tool calls named, once per tool and place, in the order first seen."""
    other_run: re.Pattern[str] = re.compile(re.escape(str(runs_folder)) + r"/([^/\s\"'`;|&()<>,]+)")
    found: dict[OutsideReference, None] = {}
    for call in _tool_calls(transcript_lines):
        for text in _texts(call.tool_input):
            for place in _places_named(text, run_folder, runs_folder, other_run, watched_places):
                found.setdefault(OutsideReference(place.kind, call.tool_name, place.path, call.from_subagent))
    return tuple(found)


@dataclass(frozen=True)
class SharedTempReuse:
    """Two runs named the same entry of a shared temporary folder, so the later one may have seen the earlier one's files."""

    entry: str
    first_run_id: str
    later_run_id: str


def find_shared_temp_reuse(
    references_by_run: Sequence[tuple[str, Sequence[OutsideReference]]],
) -> tuple[SharedTempReuse, ...]:
    """Runs are given in the order they ran; each later run is reported once per entry it shares with an earlier one."""
    first_run_by_entry: dict[str, str] = {}
    reuse: dict[SharedTempReuse, None] = {}
    for run_id, references in references_by_run:
        for reference in references:
            entry: re.Match[str] | None = SHARED_TEMP_ENTRY.match(reference.place)
            if reference.kind is not ReferenceKind.SHARED_TEMP or entry is None:
                continue
            first_run_id: str = first_run_by_entry.setdefault(entry.group(1), run_id)
            if first_run_id != run_id:
                reuse.setdefault(SharedTempReuse(entry=entry.group(1), first_run_id=first_run_id, later_run_id=run_id))
    return tuple(reuse)


@dataclass(frozen=True)
class _ToolCall:
    tool_name: str
    tool_input: object
    from_subagent: bool


@dataclass(frozen=True)
class _Place:
    kind: ReferenceKind
    path: str


def _tool_calls(transcript_lines: Iterable[str]) -> Iterator[_ToolCall]:
    for line in transcript_lines:
        try:
            event: object = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict) or event.get("type") != "assistant":
            continue
        message: object = event.get("message")
        blocks: object = message.get("content") if isinstance(message, dict) else None
        if not isinstance(blocks, list):
            continue
        for block in blocks:
            if isinstance(block, dict) and block.get("type") == "tool_use" and isinstance(block.get("name"), str):
                yield _ToolCall(
                    tool_name=block["name"],
                    tool_input=block.get("input"),
                    from_subagent=event.get("parent_tool_use_id") is not None,
                )


def _texts(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _texts(item)
    elif isinstance(value, list):
        for item in value:
            yield from _texts(item)


def _places_named(
    text: str, run_folder: Path, runs_folder: Path, other_run: re.Pattern[str], watched_places: Sequence[Path]
) -> Iterator[_Place]:
    for watched_place in watched_places:
        if str(watched_place) in text:
            yield _Place(ReferenceKind.WATCHED_PLACE, str(watched_place))
    for match in other_run.finditer(text):
        if match.group(1) != run_folder.name:
            yield _Place(ReferenceKind.OTHER_RUN, str(runs_folder / match.group(1)))
    for match in SHARED_TEMP_PATH.finditer(text):
        temp_path: str = match.group(1).rstrip("/")
        if not temp_path.startswith(str(runs_folder)):
            yield _Place(ReferenceKind.SHARED_TEMP, temp_path)
