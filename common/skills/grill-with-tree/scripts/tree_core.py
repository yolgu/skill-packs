#!/usr/bin/env python3
"""Reading and checking a grill-with-tree decision tree. Nothing in this module writes or prints.

A tree is one Markdown document, the trunk. Parts split out of it live in a folder next to the trunk
that has the trunk's name, as "<tree name>.<ID>.md" files whose front matter holds root, description,
and parent. A decision is a node line such as "- B.2 [open] Title"; a "Prerequisite:" line under a node
names a decision that has to be settled first. The trunk's "Constraints" section holds what settled
decisions rule out, and its "Interview state" section holds where the interview stands. Lines inside a
fenced code block are text only: they are never read as decisions, labels, or links.

decision_tree.py builds the commands on this module, and tree_edit.py reads and checks a tree through it.
"""

from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
NODE_LINE: re.Pattern[str] = re.compile(
    r"^(?P<indent>[ \t]*)[-*] (?P<id>[A-Z]+(?:\.\d+)*) \[(?P<status>[^\]\n]*)\] (?P<title>\S.*?)\s*$"
)
HEADING_LINE: re.Pattern[str] = re.compile(r"^#{1,6}\s")
CODE_FENCE: re.Pattern[str] = re.compile(r"^\s*(?P<fence>`{3,}|~{3,})")
POSITION_LINE: re.Pattern[str] = re.compile(r"^\s*(?:[-*]\s+)?Position:\s*(?P<value>.*)$")
DECISION_ID_TOKEN: re.Pattern[str] = re.compile(r"(?<![A-Za-z0-9.])[A-Z]+(?:\.\d+)*(?![A-Za-z0-9]|\.\d)")
LEADING_DECISION_ID: re.Pattern[str] = re.compile(r"^(?P<id>[A-Z]+(?:\.\d+)*)(?![A-Za-z0-9]|\.\d)")
TRAILING_DECISION_ID: re.Pattern[str] = re.compile(r"(?<![A-Za-z0-9])(?P<id>[A-Z]+(?:\.\d+)*)$")
WIKI_LINK_TARGET: re.Pattern[str] = re.compile(r"\[\[(?P<target>[^\]|#]+)")
MARKDOWN_FILE_LINK_TARGET: re.Pattern[str] = re.compile(r"\]\((?P<target>[^)#\s]+?\.md)\)")
LEADING_BULLET: re.Pattern[str] = re.compile(r"^[-*]\s+")
WHOLE_DECISION_ID: re.Pattern[str] = re.compile(r"^[A-Z]+(?:\.\d+)*$")
CONSTRAINT_SOURCE: re.Pattern[str] = re.compile(r"(?<![A-Za-z0-9.])(?P<id>[A-Z]+(?:\.\d+)*)\s*\)[\s.]*$")

PREREQUISITE_LABEL: str = "Prerequisite:"
TIER_LABEL: str = "Tier:"
TIERS: tuple[str, ...] = ("core", "general")
CONSTRAINTS_SECTION: str = "Constraints"
INTERVIEW_STATE_SECTION: str = "Interview state"
SESSION_LOG_SECTION: str = "Session log"
SECTION_TITLES: tuple[str, ...] = (
    "Topic", CONSTRAINTS_SECTION, INTERVIEW_STATE_SECTION, "Verified facts", "Decision tree", SESSION_LOG_SECTION,
)
SPLIT_FILE_FIELDS: tuple[str, ...] = ("root", "description", "parent")


class Status(Enum):
    OPEN = "open"
    BLOCKED = "blocked"
    SETTLED = "settled"
    WITHDRAWN = "withdrawn"

    @classmethod
    def find(cls, word: str) -> Status | None:
        for status in cls:
            if status.value == word:
                return status
        return None


class Severity(Enum):
    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class Location:
    path: Path
    line_number: int

    def describe(self) -> str:
        return f"{self.path.name}:{self.line_number}"


@dataclass(frozen=True)
class Finding:
    severity: Severity
    code: str
    message: str
    location: Location | None


@dataclass(frozen=True)
class Prerequisite:
    """A "Prerequisite:" line. node_id is None when the line names no decision ID."""

    node_id: str | None
    text: str
    location: Location


@dataclass(frozen=True)
class FileLink:
    """A line that links to another file of the tree, with the decision it sits under."""

    target_stem: str
    location: Location
    enclosing_node_id: str | None


@dataclass(frozen=True)
class TierLine:
    """A "Tier:" line. value is the word written after the label."""

    value: str
    location: Location


@dataclass(frozen=True)
class BodyLine:
    """A line written under a decision. A line inside a fenced code block is text only, never a label."""

    line_number: int
    text: str
    in_code_block: bool


@dataclass
class DecisionNode:
    node_id: str
    status_word: str
    title: str
    location: Location
    indent: int
    parent_id: str | None
    body: list[BodyLine] = field(default_factory=list)
    prerequisites: list[Prerequisite] = field(default_factory=list)
    tier_lines: list[TierLine] = field(default_factory=list)
    children_ids: list[str] = field(default_factory=list)

    @property
    def status(self) -> Status | None:
        return Status.find(self.status_word)

    @property
    def is_undecided(self) -> bool:
        return self.status in (Status.OPEN, Status.BLOCKED)

    def label_lines(self) -> list[BodyLine]:
        """The lines that can carry a label or mention a decision: everything outside code blocks."""
        return [line for line in self.body if not line.in_code_block]


@dataclass
class TreeFile:
    path: Path
    front_matter: dict[str, str]
    nodes: list[DecisionNode]
    links: list[FileLink]
    sections: dict[str, list[tuple[int, str]]]
    unclosed_code_block: Location | None

    def section(self, title: str) -> list[tuple[int, str]]:
        """The lines under the heading with this title, without node lines and lines inside code blocks."""
        return self.sections.get(title, [])


@dataclass
class DecisionTree:
    trunk: Path
    files: list[TreeFile]
    nodes_by_id: dict[str, DecisionNode]
    duplicate_nodes: list[DecisionNode]
    position_id: str | None
    read_findings: list[Finding]

    def find(self, node_id: str) -> DecisionNode | None:
        return self.nodes_by_id.get(node_id)

    def all_nodes(self) -> list[DecisionNode]:
        return sorted(self.nodes_by_id.values(), key=lambda node: id_sort_key(node.node_id))

    def axes(self) -> list[DecisionNode]:
        return [node for node in self.all_nodes() if node.parent_id is None]

    def children_of(self, node: DecisionNode) -> list[DecisionNode]:
        children: list[DecisionNode] = [self.nodes_by_id[child_id] for child_id in node.children_ids]
        return sorted(children, key=lambda child: id_sort_key(child.node_id))

    def ancestors_of(self, node: DecisionNode) -> list[DecisionNode]:
        ancestors: list[DecisionNode] = []
        visited: set[str] = {node.node_id}
        parent_id: str | None = node.parent_id
        while parent_id is not None and parent_id not in visited and parent_id in self.nodes_by_id:
            parent: DecisionNode = self.nodes_by_id[parent_id]
            ancestors.append(parent)
            visited.add(parent_id)
            parent_id = parent.parent_id
        return ancestors

    def depth_of(self, node: DecisionNode) -> int:
        return len(self.ancestors_of(node)) + 1

    def axis_of(self, node: DecisionNode) -> DecisionNode:
        ancestors: list[DecisionNode] = self.ancestors_of(node)
        return ancestors[-1] if ancestors else node

    def breadth_first(self, root: DecisionNode) -> list[DecisionNode]:
        ordered: list[DecisionNode] = []
        queue: deque[DecisionNode] = deque([root])
        visited: set[str] = set()
        while queue:
            node: DecisionNode = queue.popleft()
            if node.node_id in visited:
                continue
            visited.add(node.node_id)
            ordered.append(node)
            queue.extend(self.children_of(node))
        return ordered

    def descendants_of(self, node: DecisionNode) -> list[DecisionNode]:
        return self.breadth_first(node)[1:]


def id_sort_key(node_id: str) -> tuple[int, str, tuple[int, ...]]:
    parts: list[str] = node_id.split(".")
    numbers: tuple[int, ...] = tuple(int(part) for part in parts[1:])
    return (len(parts[0]), parts[0], numbers)


def indent_width(whitespace: str) -> int:
    return len(whitespace.expandtabs(4))


def label_text(line: str) -> str:
    """The line without indentation or a leading bullet, where label words begin."""
    return LEADING_BULLET.sub("", line.strip(), count=1)


def mention_pattern(node_id: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![A-Za-z0-9.]){re.escape(node_id)}(?![A-Za-z0-9]|\.\d)")


def decision_id_in_reference(reference: str) -> str | None:
    """The decision a "Prerequisite:" line names, written as an ID or as a wikilink to "<tree>.<ID>"."""
    wiki_match: re.Match[str] | None = WIKI_LINK_TARGET.search(reference)
    if wiki_match is not None:
        trailing: re.Match[str] | None = TRAILING_DECISION_ID.search(wiki_match.group("target").strip())
        return trailing.group("id") if trailing is not None else None
    leading: re.Match[str] | None = LEADING_DECISION_ID.match(reference.strip())
    return leading.group("id") if leading is not None else None


def link_target_stems(line: str) -> list[str]:
    wiki_targets: list[str] = [Path(match.group("target").strip()).name for match in WIKI_LINK_TARGET.finditer(line)]
    file_targets: list[str] = [Path(match.group("target")).stem for match in MARKDOWN_FILE_LINK_TARGET.finditer(line)]
    return [target[:-3] if target.endswith(".md") else target for target in wiki_targets + file_targets]


def closes_fence(line: str, open_fence: str) -> bool:
    """Whether the line closes a code block opened with open_fence: the same character, at least as long, alone."""
    stripped: str = line.strip()
    return len(stripped) >= len(open_fence) and set(stripped) == {open_fence[0]}


class TreeReader:
    """Reads a trunk document and its split files. Lines it does not know are kept as text and otherwise ignored."""

    def read(self, trunk: Path) -> DecisionTree:
        paths: list[Path] = [trunk, *self._split_file_paths(trunk)]
        files: list[TreeFile] = [self._read_file(path) for path in paths]
        nodes_by_id: dict[str, DecisionNode] = {}
        duplicate_nodes: list[DecisionNode] = []
        for tree_file in files:
            for node in tree_file.nodes:
                if node.node_id in nodes_by_id:
                    duplicate_nodes.append(node)
                else:
                    nodes_by_id[node.node_id] = node
        tree: DecisionTree = DecisionTree(
            trunk=trunk,
            files=files,
            nodes_by_id=nodes_by_id,
            duplicate_nodes=duplicate_nodes,
            position_id=self._position_id(files[0], nodes_by_id),
            read_findings=[],
        )
        self._resolve_split_file_parents(tree)
        self._link_children(tree)
        return tree

    def _split_file_paths(self, trunk: Path) -> list[Path]:
        folder: Path = trunk.parent / trunk.stem
        return sorted(folder.glob("*.md")) if folder.is_dir() else []

    def _read_file(self, path: Path) -> TreeFile:
        lines: list[str] = path.read_text(encoding="utf-8").splitlines()
        front_matter: dict[str, str]
        start: int
        front_matter, start = self._front_matter(lines)
        nodes: list[DecisionNode] = []
        links: list[FileLink] = []
        sections: dict[str, list[tuple[int, str]]] = {}
        section_lines: list[tuple[int, str]] | None = None
        open_nodes: list[DecisionNode] = []
        current: DecisionNode | None = None
        open_fence: str | None = None
        open_fence_location: Location | None = None
        for index in range(start, len(lines)):
            line: str = lines[index]
            line_number: int = index + 1
            location: Location = Location(path, line_number)
            fence_match: re.Match[str] | None = CODE_FENCE.match(line)
            if open_fence is not None or fence_match is not None:
                if open_fence is None and fence_match is not None:
                    open_fence = fence_match.group("fence")
                    open_fence_location = location
                elif open_fence is not None and closes_fence(line, open_fence):
                    open_fence = None
                    open_fence_location = None
                if current is not None:
                    current.body.append(BodyLine(line_number, line, in_code_block=True))
                continue
            node_match: re.Match[str] | None = NODE_LINE.match(line)
            if node_match is not None:
                indent: int = indent_width(node_match.group("indent"))
                while open_nodes and open_nodes[-1].indent >= indent:
                    open_nodes.pop()
                node: DecisionNode = DecisionNode(
                    node_id=node_match.group("id"),
                    status_word=node_match.group("status").strip(),
                    title=node_match.group("title"),
                    location=location,
                    indent=indent,
                    parent_id=open_nodes[-1].node_id if open_nodes else None,
                )
                nodes.append(node)
                open_nodes.append(node)
                current = node
                continue
            if HEADING_LINE.match(line):
                section_lines = sections.setdefault(line.lstrip("#").strip(), [])
                open_nodes.clear()
                current = None
                continue
            if section_lines is not None:
                section_lines.append((line_number, line))
            line_indent: int = indent_width(line[: len(line) - len(line.lstrip())])
            enclosing: list[DecisionNode] = [node for node in open_nodes if node.indent < line_indent]
            for target in link_target_stems(line):
                links.append(FileLink(target, location, enclosing[-1].node_id if enclosing else None))
            if current is None:
                continue
            current.body.append(BodyLine(line_number, line, in_code_block=False))
            text: str = label_text(line)
            if text.startswith(PREREQUISITE_LABEL):
                reference: str = text[len(PREREQUISITE_LABEL):]
                current.prerequisites.append(Prerequisite(decision_id_in_reference(reference), text, location))
            elif text.startswith(TIER_LABEL):
                current.tier_lines.append(TierLine(text[len(TIER_LABEL):].strip(), location))
        return TreeFile(path, front_matter, nodes, links, sections, open_fence_location)

    def _front_matter(self, lines: list[str]) -> tuple[dict[str, str], int]:
        if not lines or lines[0].strip() != "---":
            return {}, 0
        for index in range(1, len(lines)):
            if lines[index].strip() == "---":
                fields: dict[str, str] = {}
                for raw in lines[1:index]:
                    key: str
                    separator: str
                    value: str
                    key, separator, value = raw.partition(":")
                    if separator:
                        fields[key.strip()] = value.strip().strip('"').strip("'")
                return fields, index + 1
        return {}, 0

    def _position_id(self, trunk_file: TreeFile, nodes_by_id: dict[str, DecisionNode]) -> str | None:
        """The first decision ID on the Position line of the Interview state section, preferring one that exists."""
        for _, line in trunk_file.section(INTERVIEW_STATE_SECTION):
            position_match: re.Match[str] | None = POSITION_LINE.match(line)
            if position_match is None:
                continue
            tokens: list[str] = DECISION_ID_TOKEN.findall(position_match.group("value"))
            known: list[str] = [token for token in tokens if token in nodes_by_id]
            return (known or tokens)[0] if tokens else None
        return None

    def _resolve_split_file_parents(self, tree: DecisionTree) -> None:
        files_by_stem: dict[str, TreeFile] = {tree_file.path.stem: tree_file for tree_file in tree.files}
        for tree_file in tree.files[1:]:
            missing_fields: list[str] = [name for name in SPLIT_FILE_FIELDS if not tree_file.front_matter.get(name)]
            if missing_fields:
                tree.read_findings.append(Finding(
                    Severity.ERROR, "front-matter",
                    f"split file is missing front matter field(s): {', '.join(missing_fields)}",
                    Location(tree_file.path, 1),
                ))
            if not tree_file.nodes:
                continue
            root: DecisionNode = tree_file.nodes[0]
            declared_root: str = tree_file.front_matter.get("root", "")
            if declared_root and declared_root != root.node_id:
                tree.read_findings.append(Finding(
                    Severity.ERROR, "front-matter",
                    f"root is {declared_root} but the file's first decision is {root.node_id}",
                    Location(tree_file.path, 1),
                ))
            parent_stems: list[str] = link_target_stems(tree_file.front_matter.get("parent", ""))
            parent_file: TreeFile | None = files_by_stem.get(parent_stems[0]) if parent_stems else None
            for node in tree_file.nodes:
                if node.parent_id is None:
                    node.parent_id = self._parent_from_link(node, tree_file, parent_file, tree)

    def _parent_from_link(
        self, node: DecisionNode, tree_file: TreeFile, parent_file: TreeFile | None, tree: DecisionTree
    ) -> str | None:
        if parent_file is not None:
            for link in parent_file.links:
                if link.target_stem == tree_file.path.stem:
                    return link.enclosing_node_id
        tree.read_findings.append(Finding(
            Severity.ERROR, "front-matter",
            f"no link line to this file was found in its parent file; {node.node_id} is placed by its ID",
            node.location,
        ))
        parent_by_id: str = node.node_id.rpartition(".")[0]
        return parent_by_id if parent_by_id in tree.nodes_by_id else None

    def _link_children(self, tree: DecisionTree) -> None:
        for node in tree.all_nodes():
            parent: DecisionNode | None = tree.find(node.parent_id) if node.parent_id is not None else None
            if parent is not None:
                parent.children_ids.append(node.node_id)


@dataclass(frozen=True)
class ImpactEntry:
    node: DecisionNode
    reasons: list[str]
    line_numbers: list[int]


@dataclass(frozen=True)
class Impact:
    target: DecisionNode
    entries: list[ImpactEntry]
    constraint_mentions: list[Location]
    interview_state_mentions: list[Location]


def find_impact(tree: DecisionTree, target: DecisionNode) -> Impact:
    pattern: re.Pattern[str] = mention_pattern(target.node_id)
    descendant_ids: set[str] = {node.node_id for node in tree.descendants_of(target)}
    entries: list[ImpactEntry] = []
    for node in tree.all_nodes():
        if node is target:
            continue
        reasons: list[str] = []
        line_numbers: list[int] = []
        prerequisite_lines: list[int] = [
            prerequisite.location.line_number for prerequisite in node.prerequisites if prerequisite.node_id == target.node_id
        ]
        if prerequisite_lines:
            reasons.append("prerequisite")
            line_numbers.extend(prerequisite_lines)
        mention_lines: list[int] = [
            line.line_number for line in node.label_lines()
            if pattern.search(line.text) and not label_text(line.text).startswith(PREREQUISITE_LABEL)
        ]
        if mention_lines:
            reasons.append("mention")
            line_numbers.extend(mention_lines)
        if node.node_id in descendant_ids:
            reasons.append("descendant")
        if reasons:
            entries.append(ImpactEntry(node, reasons, sorted(line_numbers)))
    trunk_file: TreeFile = tree.files[0]
    return Impact(
        target=target,
        entries=entries,
        constraint_mentions=section_mentions(trunk_file, CONSTRAINTS_SECTION, pattern),
        interview_state_mentions=section_mentions(trunk_file, INTERVIEW_STATE_SECTION, pattern),
    )


def section_mentions(trunk_file: TreeFile, title: str, pattern: re.Pattern[str]) -> list[Location]:
    return [Location(trunk_file.path, line_number) for line_number, text in trunk_file.section(title) if pattern.search(text)]


class TreeChecker:
    """Structural checks that are deterministic and easy to get wrong by hand. Never edits the tree."""

    def __init__(self, tree: DecisionTree) -> None:
        self.tree: DecisionTree = tree

    def check(self) -> list[Finding]:
        findings: list[Finding] = list(self.tree.read_findings)
        findings.extend(self._unclosed_code_blocks())
        findings.extend(self._duplicate_ids())
        findings.extend(self._unknown_statuses())
        findings.extend(self._unknown_tiers())
        findings.extend(self._prerequisite_targets())
        findings.extend(self._withdrawn_prerequisites())
        findings.extend(self._prerequisite_cycles())
        findings.extend(self._statuses_against_prerequisites())
        findings.extend(self._split_file_links())
        findings.extend(self._constraint_sources())
        return findings

    def _unclosed_code_blocks(self) -> list[Finding]:
        return [
            Finding(
                Severity.ERROR, "unclosed-code-block",
                "the code block opened here is never closed, so nothing after it is read as a decision; close it",
                tree_file.unclosed_code_block,
            )
            for tree_file in self.tree.files
            if tree_file.unclosed_code_block is not None
        ]

    def _duplicate_ids(self) -> list[Finding]:
        return [
            Finding(
                Severity.ERROR, "duplicate-id",
                f"{node.node_id} is already used at {self.tree.nodes_by_id[node.node_id].location.describe()}",
                node.location,
            )
            for node in self.tree.duplicate_nodes
        ]

    def _unknown_statuses(self) -> list[Finding]:
        allowed: str = ", ".join(status.value for status in Status)
        return [
            Finding(Severity.ERROR, "unknown-status", f"{node.node_id} has status '{node.status_word}'; use one of {allowed}", node.location)
            for node in self._every_node()
            if node.status is None
        ]

    def _unknown_tiers(self) -> list[Finding]:
        allowed: str = ", ".join(TIERS)
        return [
            Finding(Severity.ERROR, "unknown-tier", f"{node.node_id} has tier '{tier_line.value}'; use one of {allowed}", tier_line.location)
            for node in self._every_node()
            for tier_line in node.tier_lines
            if tier_line.value not in TIERS
        ]

    def _withdrawn_prerequisites(self) -> list[Finding]:
        findings: list[Finding] = []
        for node in self.tree.all_nodes():
            if not node.is_undecided:
                continue
            for prerequisite in node.prerequisites:
                named: DecisionNode | None = self.tree.find(prerequisite.node_id) if prerequisite.node_id is not None else None
                if named is not None and named.status is Status.WITHDRAWN:
                    findings.append(Finding(
                        Severity.ERROR, "withdrawn-prerequisite",
                        f"{node.node_id} waits on {named.node_id}, which is withdrawn and will never be settled; "
                        f"withdraw {node.node_id} too, or update its {PREREQUISITE_LABEL} line",
                        prerequisite.location,
                    ))
        return findings

    def _split_file_links(self) -> list[Finding]:
        """A link to "<tree name>.<ID>" has to lead to a split file; the decisions behind a dead link are not read."""
        prefix: str = f"{self.tree.trunk.stem}."
        file_stems: set[str] = {tree_file.path.stem for tree_file in self.tree.files}
        return [
            Finding(
                Severity.ERROR, "missing-split-file",
                f"the link to {link.target_stem} leads to no file in {self.tree.trunk.stem}/; restore the file or remove the link",
                link.location,
            )
            for tree_file in self.tree.files
            for link in tree_file.links
            if link.target_stem.startswith(prefix)
            and WHOLE_DECISION_ID.match(link.target_stem[len(prefix):]) is not None
            and link.target_stem not in file_stems
        ]

    def _constraint_sources(self) -> list[Finding]:
        """Warnings: a constraint ends with the decision it comes from, and that decision should still stand."""
        findings: list[Finding] = []
        trunk_file: TreeFile = self.tree.files[0]
        for line_number, line in trunk_file.section(CONSTRAINTS_SECTION):
            source_match: re.Match[str] | None = CONSTRAINT_SOURCE.search(line)
            if source_match is None:
                continue
            source_id: str = source_match.group("id")
            source: DecisionNode | None = self.tree.find(source_id)
            problem: str | None = None
            if source is None:
                problem = f"the constraint comes from {source_id}, but no such decision exists; fix the reference or remove the constraint"
            elif source.status is Status.WITHDRAWN:
                problem = f"the constraint comes from {source_id}, which is withdrawn; remove the constraint or name the decision that replaced it"
            if problem is not None:
                findings.append(Finding(Severity.WARNING, "constraint-source", problem, Location(trunk_file.path, line_number)))
        return findings

    def _prerequisite_targets(self) -> list[Finding]:
        findings: list[Finding] = []
        for node in self._every_node():
            for prerequisite in node.prerequisites:
                if prerequisite.node_id is None:
                    findings.append(Finding(
                        Severity.ERROR, "prerequisite-format",
                        f"the {PREREQUISITE_LABEL} line under {node.node_id} names no decision ID: '{prerequisite.text}'",
                        prerequisite.location,
                    ))
                elif self.tree.find(prerequisite.node_id) is None:
                    findings.append(Finding(
                        Severity.ERROR, "missing-prerequisite",
                        f"{node.node_id} names {prerequisite.node_id} as a prerequisite, but no such decision exists",
                        prerequisite.location,
                    ))
        return findings

    def _prerequisite_cycles(self) -> list[Finding]:
        findings: list[Finding] = []
        reported: set[tuple[str, ...]] = set()
        for start in self.tree.all_nodes():
            for cycle in self._cycles_from(start.node_id, [start.node_id]):
                rotation: int = cycle.index(min(cycle, key=id_sort_key))
                canonical: tuple[str, ...] = tuple(cycle[rotation:] + cycle[:rotation])
                if canonical in reported:
                    continue
                reported.add(canonical)
                findings.append(Finding(
                    Severity.ERROR, "prerequisite-cycle",
                    "prerequisites form a cycle: " + " -> ".join(canonical + (canonical[0],)),
                    self.tree.nodes_by_id[canonical[0]].location,
                ))
        return findings

    def _cycles_from(self, node_id: str, path: list[str]) -> list[list[str]]:
        cycles: list[list[str]] = []
        node: DecisionNode | None = self.tree.find(node_id)
        if node is None:
            return cycles
        for prerequisite in node.prerequisites:
            next_id: str | None = prerequisite.node_id
            if next_id is None or self.tree.find(next_id) is None:
                continue
            if next_id == path[0]:
                cycles.append(list(path))
            elif next_id not in path and id_sort_key(next_id) > id_sort_key(path[0]):
                cycles.extend(self._cycles_from(next_id, path + [next_id]))
        return cycles

    def _statuses_against_prerequisites(self) -> list[Finding]:
        findings: list[Finding] = []
        for node in self.tree.all_nodes():
            known: list[DecisionNode] = [
                self.tree.nodes_by_id[prerequisite.node_id]
                for prerequisite in node.prerequisites
                if prerequisite.node_id is not None and prerequisite.node_id in self.tree.nodes_by_id
            ]
            unsettled: list[DecisionNode] = [prerequisite for prerequisite in known if prerequisite.status is not Status.SETTLED]
            pending: list[DecisionNode] = [prerequisite for prerequisite in unsettled if prerequisite.status is not Status.WITHDRAWN]
            if node.status is Status.OPEN and pending:
                names: str = ", ".join(f"{prerequisite.node_id} ({prerequisite.status_word})" for prerequisite in pending)
                findings.append(Finding(
                    Severity.ERROR, "status-mismatch",
                    f"{node.node_id} is open but waits on {names}; mark it blocked, or update the {PREREQUISITE_LABEL} line if that premise is gone",
                    node.location,
                ))
            if node.status is Status.BLOCKED and not node.prerequisites:
                findings.append(Finding(
                    Severity.ERROR, "status-mismatch",
                    f"{node.node_id} is blocked but has no {PREREQUISITE_LABEL} line; add the prerequisite or mark it open",
                    node.location,
                ))
            elif node.status is Status.BLOCKED and known and not unsettled and len(known) == len(node.prerequisites):
                findings.append(Finding(
                    Severity.ERROR, "status-mismatch",
                    f"{node.node_id} is blocked but every prerequisite is settled; mark it open",
                    node.location,
                ))
        return findings

    def _every_node(self) -> list[DecisionNode]:
        return self.tree.all_nodes() + self.tree.duplicate_nodes


@dataclass(frozen=True)
class NodeDetail:
    """One decision as a reader needs it: the line down from its axis, its own text, and its children."""

    node: DecisionNode
    path: list[DecisionNode]
    body: list[str]
    children: list[DecisionNode]


def describe_node(tree: DecisionTree, node: DecisionNode) -> NodeDetail:
    return NodeDetail(
        node=node,
        path=list(reversed(tree.ancestors_of(node))),
        body=own_text(node),
        children=tree.children_of(node),
    )


def own_text(node: DecisionNode) -> list[str]:
    """The lines written under the node itself, without their indentation or the blank lines around them.

    A line indented no deeper than the node line, such as a link to a split file after the node, sits
    outside the decision and is left out.
    """
    lines: list[str] = [
        line.text for line in node.body
        if not line.text.strip() or indent_width(line.text[: len(line.text) - len(line.text.lstrip())]) > node.indent
    ]
    while lines and not lines[-1].strip():
        lines.pop()
    while lines and not lines[0].strip():
        lines.pop(0)
    margin: int = min((len(line) - len(line.lstrip()) for line in lines if line.strip()), default=0)
    return [line[margin:] for line in lines]
