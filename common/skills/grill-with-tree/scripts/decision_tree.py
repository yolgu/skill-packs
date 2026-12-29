#!/usr/bin/env python3
"""Read-only operations on a grill-with-tree decision tree.

A tree is one Markdown document, the trunk. Parts split out of it live in a folder next to the trunk
that has the trunk's name, as "<tree name>.<ID>.md" files whose front matter holds root, description,
and parent. A decision is a node line such as "- B.2 [open] Title"; a "Prerequisite:" line under a node
names a decision that has to be settled first.

Commands:
  map <tree>           decision map: totals, axes, outline, waiting questions, unconfirmed interpretations
  next <tree>          the next decision to ask: an unsettled prerequisite first, then the shallowest
                       undecided decision in the current axis, then the next axis
  check <tree>         structural problems; never edits the tree
  impact <tree> <ID>   decisions that name <ID> as a prerequisite, mention it, or sit under it
  show <tree> <ID>     one decision: where it is, the line down to it, its own text, and its children

Add --json to any command for machine-readable output.
Exit codes: 0 success (for check: no errors), 1 check found errors, 2 the tree could not be read or the
command was used incorrectly.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from tree_core import (
    CONSTRAINTS_SECTION,
    INTERVIEW_STATE_SECTION,
    PREREQUISITE_LABEL,
    DecisionNode,
    DecisionTree,
    Finding,
    Impact,
    Location,
    NodeDetail,
    Severity,
    Status,
    TreeChecker,
    TreeReader,
    describe_node,
    find_impact,
    label_text,
)

RECOMMENDATION_STEM: str = "Recommendation"
CONFIRMED_INTERPRETATION_STEM: str = "Confirmed interpretation"
INTERPRETATION_STEM: str = "Model interpretation"
UNCONFIRMED_INTERPRETATION_LABEL: str = f"{INTERPRETATION_STEM} (unconfirmed):"
DATED_LABEL_STEMS: tuple[str, ...] = (
    "Superseded", "Derived", "User decision", CONFIRMED_INTERPRETATION_STEM, RECOMMENDATION_STEM, "Moved", "Withdrawn with parent",
)
RECOMMENDATION_LINE: re.Pattern[str] = re.compile(rf"^{RECOMMENDATION_STEM} \(\d{{4}}-\d{{2}}-\d{{2}}")
LABEL_DATE: re.Pattern[str] = re.compile(r"^ \(\d{4}-\d{2}-\d{2}")
LABEL_OPENERS: tuple[str, ...] = (" (", "(", ":")


def has_recommendation(node: DecisionNode) -> bool:
    return any(RECOMMENDATION_LINE.match(label_text(line.text)) for line in node.label_lines())


def unconfirmed_interpretation_lines(node: DecisionNode) -> list[tuple[int, str]]:
    return [
        (line.line_number, line.text.strip())
        for line in node.label_lines()
        if label_text(line.text).startswith(UNCONFIRMED_INTERPRETATION_LABEL)
    ]


@dataclass(frozen=True)
class NextDecision:
    node: DecisionNode | None
    reasons: list[str]


class NextDecisionFinder:
    """The question order: an unsettled prerequisite first, then the shallowest undecided decision in the
    current axis (siblings before children), then the next axis."""

    def __init__(self, tree: DecisionTree) -> None:
        self.tree: DecisionTree = tree

    def find(self, position_id: str | None) -> NextDecision:
        axes: list[DecisionNode] = self.tree.axes()
        if not axes:
            return NextDecision(None, ["the tree has no decision nodes"])
        reasons: list[str] = []
        start_index: int = 0
        position: DecisionNode | None = self.tree.find(position_id) if position_id is not None else None
        if position is not None:
            start_axis: DecisionNode = self.tree.axis_of(position)
            start_index = [axis.node_id for axis in axes].index(start_axis.node_id)
            reasons.append(f"current position is {position_id}, so the search starts in axis {start_axis.node_id}")
        elif position_id is not None:
            reasons.append(f"position {position_id} is not a decision in this tree; the search starts in axis {axes[0].node_id}")
        for offset in range(len(axes)):
            axis: DecisionNode = axes[(start_index + offset) % len(axes)]
            for candidate in self.tree.breadth_first(axis):
                if not candidate.is_undecided:
                    continue
                target: DecisionNode | None
                chain: list[str]
                target, chain = self._answerable_from(candidate, set())
                if target is not None:
                    found: list[str] = [f"{candidate.node_id} is the shallowest undecided decision in axis {axis.node_id}"]
                    return NextDecision(target, reasons + found + chain + [f"ask {target.node_id}"])
            reasons.append(f"axis {axis.node_id} has no decision that can be answered now")
        undecided: list[DecisionNode] = [node for node in self.tree.all_nodes() if node.is_undecided]
        if not undecided:
            return NextDecision(None, reasons + ["every decision is settled or withdrawn"])
        blocked_ids: str = ", ".join(node.node_id for node in undecided)
        return NextDecision(None, reasons + [f"only decisions that cannot be answered now remain: {blocked_ids}"])

    def _answerable_from(self, node: DecisionNode, visiting: set[str]) -> tuple[DecisionNode | None, list[str]]:
        if node.node_id in visiting:
            return None, [f"{node.node_id} is part of a prerequisite cycle"]
        visiting.add(node.node_id)
        prerequisites: list[DecisionNode] = [
            prerequisite for prerequisite in self._prerequisite_nodes(node) if prerequisite.status is not Status.SETTLED
        ]
        answerable_prerequisites: list[DecisionNode] = [prerequisite for prerequisite in prerequisites if prerequisite.is_undecided]
        unusable_references: bool = len(answerable_prerequisites) < len(prerequisites) or self._has_missing_prerequisite(node)
        if not prerequisites and not unusable_references:
            if node.status is Status.BLOCKED:
                return node, [f"{node.node_id} is marked blocked but every prerequisite is settled; change it to open"]
            return node, []
        for prerequisite in answerable_prerequisites:
            target: DecisionNode | None
            notes: list[str]
            target, notes = self._answerable_from(prerequisite, visiting)
            if target is not None:
                return target, [f"{node.node_id} waits on {prerequisite.node_id} ({PREREQUISITE_LABEL.rstrip(':')})"] + notes
        return None, [f"{node.node_id} waits on prerequisites that cannot be answered now"]

    def _prerequisite_nodes(self, node: DecisionNode) -> list[DecisionNode]:
        found: list[DecisionNode | None] = [
            self.tree.find(prerequisite.node_id) for prerequisite in node.prerequisites if prerequisite.node_id is not None
        ]
        return [prerequisite for prerequisite in found if prerequisite is not None]

    def _has_missing_prerequisite(self, node: DecisionNode) -> bool:
        return any(prerequisite.node_id is None or self.tree.find(prerequisite.node_id) is None for prerequisite in node.prerequisites)


def label_problem(text: str) -> str | None:
    """Why a label line breaks the literal label format, or None when it is fine or is not a label line."""
    if text.startswith(INTERPRETATION_STEM) and text[len(INTERPRETATION_STEM):].startswith(LABEL_OPENERS):
        if not text.startswith(UNCONFIRMED_INTERPRETATION_LABEL):
            return (
                f"write an unconfirmed interpretation as '{UNCONFIRMED_INTERPRETATION_LABEL}', "
                f"or relabel it '{CONFIRMED_INTERPRETATION_STEM} (YYYY-MM-DD):' once confirmed"
            )
        return None
    for stem in DATED_LABEL_STEMS:
        rest: str = text[len(stem):]
        if text.startswith(stem) and rest.startswith(LABEL_OPENERS) and LABEL_DATE.match(rest) is None:
            return f"'{stem}' needs a date right after it, as '{stem} (YYYY-MM-DD…)'"
    return None


def label_format_findings(tree: DecisionTree) -> list[Finding]:
    """Warnings, not errors: these labels carry meaning for people but not for reading the tree."""
    findings: list[Finding] = []
    for node in tree.all_nodes() + tree.duplicate_nodes:
        for line in node.label_lines():
            problem: str | None = label_problem(label_text(line.text))
            if problem is not None:
                findings.append(Finding(
                    Severity.WARNING, "label-format", f"under {node.node_id}: {problem}", Location(node.location.path, line.line_number)
                ))
    return findings


def check_findings(tree: DecisionTree) -> list[Finding]:
    """Everything the check command reports: structural problems first, then label-format warnings."""
    return TreeChecker(tree).check() + label_format_findings(tree)


@dataclass(frozen=True)
class AxisSummary:
    axis: DecisionNode
    decision_count: int
    status_counts: dict[str, int]
    max_depth: int


@dataclass(frozen=True)
class TreeMap:
    tree: DecisionTree
    status_counts: dict[str, int]
    axes: list[AxisSummary]
    outline: list[tuple[int, DecisionNode]]
    waiting_questions: list[DecisionNode]
    unconfirmed_interpretations: list[tuple[DecisionNode, int, str]]


def build_map(tree: DecisionTree) -> TreeMap:
    axes: list[AxisSummary] = []
    outline: list[tuple[int, DecisionNode]] = []
    for axis in tree.axes():
        members: list[DecisionNode] = tree.breadth_first(axis)
        axes.append(AxisSummary(
            axis=axis,
            decision_count=len(members),
            status_counts=count_statuses(members),
            max_depth=max(tree.depth_of(member) for member in members),
        ))
        outline.extend(depth_first_outline(tree, axis, 1))
    return TreeMap(
        tree=tree,
        status_counts=count_statuses(tree.all_nodes()),
        axes=axes,
        outline=outline,
        waiting_questions=[node for node in tree.all_nodes() if node.is_undecided and has_recommendation(node)],
        unconfirmed_interpretations=[
            (node, line_number, text) for node in tree.all_nodes() for line_number, text in unconfirmed_interpretation_lines(node)
        ],
    )


def depth_first_outline(tree: DecisionTree, node: DecisionNode, depth: int) -> list[tuple[int, DecisionNode]]:
    lines: list[tuple[int, DecisionNode]] = [(depth, node)]
    for child in tree.children_of(node):
        lines.extend(depth_first_outline(tree, child, depth + 1))
    return lines


def count_statuses(nodes: list[DecisionNode]) -> dict[str, int]:
    counts: dict[str, int] = {status.value: 0 for status in Status}
    for node in nodes:
        counts[node.status_word] = counts.get(node.status_word, 0) + 1
    return counts


def format_counts(counts: dict[str, int]) -> str:
    return ", ".join(f"{word} {count}" for word, count in counts.items() if count)


def node_label(node: DecisionNode) -> str:
    return f"{node.node_id} [{node.status_word}] {node.title}"


def node_json(node: DecisionNode) -> dict[str, object]:
    return {
        "id": node.node_id,
        "status": node.status_word,
        "title": node.title,
        "parent": node.parent_id,
        "location": node.location.describe(),
        "prerequisites": [prerequisite.node_id for prerequisite in node.prerequisites],
    }


def finding_json(finding: Finding) -> dict[str, object]:
    return {
        "severity": finding.severity.value,
        "code": finding.code,
        "message": finding.message,
        "location": finding.location.describe() if finding.location is not None else None,
    }


def render_map(tree_map: TreeMap) -> str:
    tree: DecisionTree = tree_map.tree
    total: int = sum(tree_map.status_counts.values())
    lines: list[str] = [f"tree: {tree.trunk} ({len(tree.files)} file(s))", f"position: {tree.position_id or 'none'}"]
    lines.append(f"decisions: {total} ({format_counts(tree_map.status_counts)})")
    lines.append("axes:")
    for summary in tree_map.axes:
        lines.append(
            f"  {node_label(summary.axis)} - {summary.decision_count} decision(s) "
            f"({format_counts(summary.status_counts)}), depth {summary.max_depth}"
        )
    lines.append("outline:")
    for depth, node in tree_map.outline:
        prerequisites: list[str] = [prerequisite.node_id or "?" for prerequisite in node.prerequisites]
        suffix: str = f"  ({PREREQUISITE_LABEL} {', '.join(prerequisites)})" if prerequisites else ""
        lines.append(f"{'  ' * depth}{node_label(node)}{suffix}")
    lines.append(f"waiting questions (undecided, with a {RECOMMENDATION_STEM} line):")
    lines.extend(f"  {node_label(node)}" for node in tree_map.waiting_questions)
    if not tree_map.waiting_questions:
        lines.append("  none")
    lines.append("unconfirmed interpretation lines (judge whether each is still live):")
    lines.extend(f"  {node.node_id} line {line_number}: {text}" for node, line_number, text in tree_map.unconfirmed_interpretations)
    if not tree_map.unconfirmed_interpretations:
        lines.append("  none")
    if len(tree.files) > 1:
        lines.append("files:")
        for tree_file in tree.files[1:]:
            front_matter: dict[str, str] = tree_file.front_matter
            lines.append(
                f"  {tree_file.path.name}: root {front_matter.get('root', '?')}, parent {front_matter.get('parent', '?')}, "
                f"{front_matter.get('description', '')}"
            )
    return "\n".join(lines)


def map_json(tree_map: TreeMap) -> dict[str, object]:
    tree: DecisionTree = tree_map.tree
    return {
        "tree": str(tree.trunk),
        "position": tree.position_id,
        "status_counts": tree_map.status_counts,
        "axes": [
            {
                "id": summary.axis.node_id,
                "title": summary.axis.title,
                "status": summary.axis.status_word,
                "decision_count": summary.decision_count,
                "status_counts": summary.status_counts,
                "max_depth": summary.max_depth,
            }
            for summary in tree_map.axes
        ],
        "outline": [{"depth": depth, **node_json(node)} for depth, node in tree_map.outline],
        "waiting_questions": [node.node_id for node in tree_map.waiting_questions],
        "unconfirmed_interpretations": [
            {"id": node.node_id, "line": line_number, "text": text} for node, line_number, text in tree_map.unconfirmed_interpretations
        ],
        "files": [{"path": str(tree_file.path), **tree_file.front_matter} for tree_file in tree.files[1:]],
    }


def render_next(next_decision: NextDecision) -> str:
    head: str = f"next: {node_label(next_decision.node)}" if next_decision.node is not None else "next: none"
    return "\n".join([head, *[f"  - {reason}" for reason in next_decision.reasons]])


def render_findings(findings: list[Finding]) -> str:
    errors: int = sum(1 for finding in findings if finding.severity is Severity.ERROR)
    lines: list[str] = [
        f"{finding.severity.value} {finding.code} {finding.location.describe() if finding.location else '-'}: {finding.message}"
        for finding in findings
    ]
    lines.append(f"{errors} error(s), {len(findings) - errors} warning(s)")
    return "\n".join(lines)


def render_impact(impact: Impact) -> str:
    lines: list[str] = [f"impact of {node_label(impact.target)}:"]
    for entry in impact.entries:
        where: str = f" at line(s) {', '.join(str(number) for number in entry.line_numbers)}" if entry.line_numbers else ""
        lines.append(f"  {node_label(entry.node)} - {', '.join(entry.reasons)}{where}")
    if not impact.entries:
        lines.append("  no decision depends on, mentions, or sits under it")
    for location in impact.constraint_mentions:
        lines.append(f"  {CONSTRAINTS_SECTION} mentions it at {location.describe()}")
    for location in impact.interview_state_mentions:
        lines.append(f"  {INTERVIEW_STATE_SECTION} mentions it at {location.describe()}")
    return "\n".join(lines)


def impact_json(impact: Impact) -> dict[str, object]:
    return {
        "target": node_json(impact.target),
        "entries": [
            {**node_json(entry.node), "reasons": entry.reasons, "lines": entry.line_numbers} for entry in impact.entries
        ],
        "constraint_mentions": [location.describe() for location in impact.constraint_mentions],
        "interview_state_mentions": [location.describe() for location in impact.interview_state_mentions],
    }


def render_node(detail: NodeDetail) -> str:
    path: str = " > ".join(node_label(ancestor) for ancestor in detail.path) if detail.path else "none (top-level axis)"
    lines: list[str] = [node_label(detail.node), f"  at: {detail.node.location.describe()}", f"  path: {path}"]
    lines.append("  body:" if detail.body else "  body: none")
    lines.extend(f"    {line}" if line else "" for line in detail.body)
    lines.append("  children:" if detail.children else "  children: none")
    lines.extend(f"    {node_label(child)}" for child in detail.children)
    return "\n".join(lines)


def node_detail_json(detail: NodeDetail) -> dict[str, object]:
    return {
        **node_json(detail.node),
        "path": [ancestor.node_id for ancestor in detail.path],
        "body": detail.body,
        "children": [node_json(child) for child in detail.children],
    }


def build_parser() -> argparse.ArgumentParser:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description="Read-only operations on a grill-with-tree decision tree."
    )
    commands: argparse._SubParsersAction[argparse.ArgumentParser] = parser.add_subparsers(dest="command", required=True)
    for name, summary in (("map", "decision map"), ("next", "next decision to ask"), ("check", "structural problems")):
        command: argparse.ArgumentParser = commands.add_parser(name, help=summary)
        command.add_argument("tree", type=Path, help="the trunk document")
        command.add_argument("--json", action="store_true", help="machine-readable output")
        if name == "next":
            command.add_argument("--from", dest="position", help="start from this decision instead of the Position line")
    for name, summary in (("impact", "decisions affected by a decision"), ("show", "one decision with its own text")):
        node_command: argparse.ArgumentParser = commands.add_parser(name, help=summary)
        node_command.add_argument("tree", type=Path, help="the trunk document")
        node_command.add_argument("node_id", help="the decision ID, such as B.2")
        node_command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def emit(text: str, payload: dict[str, object], as_json: bool) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2) if as_json else text)


def main(argv: list[str] | None = None) -> int:
    arguments: argparse.Namespace = build_parser().parse_args(argv)
    try:
        tree: DecisionTree = TreeReader().read(arguments.tree)
    except (OSError, UnicodeDecodeError) as error:
        print(f"cannot read the tree: {error}", file=sys.stderr)
        return 2
    if arguments.command == "map":
        tree_map: TreeMap = build_map(tree)
        emit(render_map(tree_map), map_json(tree_map), arguments.json)
        return 0
    if arguments.command == "next":
        next_decision: NextDecision = NextDecisionFinder(tree).find(arguments.position or tree.position_id)
        payload: dict[str, object] = {
            "next": node_json(next_decision.node) if next_decision.node is not None else None,
            "reasons": next_decision.reasons,
        }
        emit(render_next(next_decision), payload, arguments.json)
        return 0
    if arguments.command == "check":
        findings: list[Finding] = check_findings(tree)
        emit(render_findings(findings), {"findings": [finding_json(finding) for finding in findings]}, arguments.json)
        return 1 if any(finding.severity is Severity.ERROR for finding in findings) else 0
    target: DecisionNode | None = tree.find(arguments.node_id)
    if target is None:
        print(f"no decision {arguments.node_id} in {arguments.tree}", file=sys.stderr)
        return 2
    if arguments.command == "show":
        detail: NodeDetail = describe_node(tree, target)
        emit(render_node(detail), node_detail_json(detail), arguments.json)
        return 0
    impact: Impact = find_impact(tree, target)
    emit(render_impact(impact), impact_json(impact), arguments.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
