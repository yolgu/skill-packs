#!/usr/bin/env python3
"""Apply the edits of one reply to one grill-with-tree file, all together or not at all.

Usage:
  tree_edit.py <tree file> <edits file> [--backup-dir DIR]

The edits file is a JSON list. Each item is one of:
  {"replace": "<text>", "with": "<text>"}   replace a text that occurs exactly once in the file
  {"after": "<text>", "add": "<text>"}      insert right after a text that occurs exactly once in the file
  {"record": "<line>"}                      add a line at the end of the Session log section

Edits apply in order, each to the result of the one before it. If any edit cannot apply, the file is
left as it was. With --backup-dir, the file as it was is copied there before it is written. After
writing, the tree is checked the way "decision_tree.py check" does; a split file is checked from its trunk.

Exit codes: 0 the edits were applied and the check found no errors, 1 the edits were applied and the
check found errors, 2 nothing was written.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import decision_tree
import tree_core

SESSION_LOG_HEADING: re.Pattern[str] = re.compile(rf"^#{{1,6}}\s+{re.escape(tree_core.SESSION_LOG_SECTION)}\s*$")
PREVIEW_LENGTH: int = 60


class EditRejected(Exception):
    """An edit that cannot be read or applied. Nothing has been written when it is raised."""


class TreeEdit(ABC):
    @abstractmethod
    def apply(self, text: str) -> str:
        """The text after this edit. Raises EditRejected when the edit does not fit the text."""


@dataclass(frozen=True)
class Replacement(TreeEdit):
    old: str
    new: str

    def apply(self, text: str) -> str:
        require_single_occurrence(text, self.old)
        return text.replace(self.old, self.new)


@dataclass(frozen=True)
class Insertion(TreeEdit):
    anchor: str
    addition: str

    def apply(self, text: str) -> str:
        require_single_occurrence(text, self.anchor)
        return text.replace(self.anchor, self.anchor + self.addition)


@dataclass(frozen=True)
class SessionRecord(TreeEdit):
    line: str

    def apply(self, text: str) -> str:
        lines: list[str] = text.split("\n")
        headings: list[int] = [index for index, line in enumerate(lines) if SESSION_LOG_HEADING.match(line)]
        if len(headings) != 1:
            raise EditRejected(f"expected one {tree_core.SESSION_LOG_SECTION} section but found {len(headings)}")
        heading: int = headings[0]
        section_end: int = next(
            (index for index in range(heading + 1, len(lines)) if tree_core.HEADING_LINE.match(lines[index])), len(lines)
        )
        last_written: int = section_end - 1
        while last_written > heading and not lines[last_written].strip():
            last_written -= 1
        added: list[str] = [self.line] if last_written > heading else ["", self.line]
        lines[last_written + 1:last_written + 1] = added
        return "\n".join(lines)


def require_single_occurrence(text: str, fragment: str) -> None:
    count: int = text.count(fragment)
    if count != 1:
        preview: str = fragment[:PREVIEW_LENGTH] + ("…" if len(fragment) > PREVIEW_LENGTH else "")
        raise EditRejected(f"expected the text exactly once but found it {count} time(s): {preview!r}")


@dataclass(frozen=True)
class EditPlan:
    """The edits of one reply, in the order they apply."""

    edits: list[TreeEdit]

    @classmethod
    def read(cls, edits_file: Path) -> EditPlan:
        try:
            items: object = json.loads(edits_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise EditRejected(f"the edits file is not valid JSON: {error}") from error
        if not isinstance(items, list) or not items:
            raise EditRejected("the edits file must hold a JSON list with at least one edit")
        edits: list[TreeEdit] = []
        for number, item in enumerate(items, start=1):
            try:
                edits.append(edit_from(item))
            except EditRejected as rejection:
                raise EditRejected(f"edit {number}: {rejection}") from rejection
        return cls(edits)

    def apply(self, text: str) -> str:
        for number, edit in enumerate(self.edits, start=1):
            try:
                text = edit.apply(text)
            except EditRejected as rejection:
                raise EditRejected(f"edit {number}: {rejection}") from rejection
        return text


def edit_from(item: object) -> TreeEdit:
    if not isinstance(item, dict) or not all(isinstance(key, str) and isinstance(value, str) for key, value in item.items()):
        raise EditRejected("an edit must be a JSON object whose values are text")
    keys: set[str] = set(item)
    if keys == {"replace", "with"}:
        return Replacement(old=require_text(item, "replace"), new=item["with"])
    if keys == {"after", "add"}:
        return Insertion(anchor=require_text(item, "after"), addition=require_text(item, "add"))
    if keys == {"record"}:
        return SessionRecord(line=require_text(item, "record"))
    raise EditRejected(f"unknown keys {sorted(keys)}; use replace and with, after and add, or record")


def require_text(item: dict[str, str], key: str) -> str:
    if not item[key]:
        raise EditRejected(f"'{key}' must not be empty")
    return item[key]


def trunk_of(tree_file: Path) -> Path:
    """The document to check from. A split file "<tree name>.<ID>.md" lives in a folder named after its trunk."""
    folder: Path = tree_file.parent
    trunk: Path = folder.parent / f"{folder.name}.md"
    is_split_file: bool = tree_file.name.startswith(f"{folder.name}.") and trunk.is_file()
    return trunk if is_split_file else tree_file


def back_up(tree_file: Path, backup_dir: Path, taken_at: datetime) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup: Path = backup_dir / f"{tree_file.stem}.{taken_at:%Y%m%d-%H%M%S-%f}{tree_file.suffix}"
    shutil.copyfile(tree_file, backup)
    return backup


def write_whole(tree_file: Path, text: str) -> None:
    """Replace the file in one step, so a reader never sees it half written."""
    pending: Path = tree_file.with_name(f"{tree_file.name}.pending")
    pending.write_bytes(text.encode("utf-8"))
    shutil.copymode(tree_file, pending)
    os.replace(pending, tree_file)


def build_parser() -> argparse.ArgumentParser:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description="Apply the edits of one reply to one grill-with-tree file, all together or not at all."
    )
    parser.add_argument("tree_file", type=Path, help="the trunk document or one split file")
    parser.add_argument("edits_file", type=Path, help="a JSON list of edits")
    parser.add_argument("--backup-dir", type=Path, help="copy the file as it was into this folder before writing")
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments: argparse.Namespace = build_parser().parse_args(argv)
    tree_file: Path = arguments.tree_file.resolve()
    try:
        original: str = tree_file.read_bytes().decode("utf-8")
        plan: EditPlan = EditPlan.read(arguments.edits_file)
        edited: str = plan.apply(original)
        backup: Path | None = (
            back_up(tree_file, arguments.backup_dir, datetime.now()) if arguments.backup_dir is not None else None
        )
        write_whole(tree_file, edited)
    except (OSError, UnicodeDecodeError, EditRejected) as error:
        print(f"nothing was written: {error}", file=sys.stderr)
        return 2
    print(f"applied {len(plan.edits)} edit(s) to {tree_file}")
    if backup is not None:
        print(f"backup: {backup}")
    findings: list[tree_core.Finding] = decision_tree.check_findings(tree_core.TreeReader().read(trunk_of(tree_file)))
    print(decision_tree.render_findings(findings))
    return 1 if any(finding.severity is tree_core.Severity.ERROR for finding in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
