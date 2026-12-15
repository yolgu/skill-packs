"""Grade a grill-with-tree start: the skill ran, its start stage was delegated, and the tree exists.

The work folder is only read, never changed.
"""

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

SKILL_NAME: str = "grill-with-tree"
TREE_GLOB: str = "outputs/*-decision-tree.md"

# Tree Schema, "Tree document": the sections of a tree document, in order.
REQUIRED_SECTIONS: tuple[str, ...] = (
    "Topic",
    "Constraints",
    "Interview state",
    "Verified facts",
    "Decision tree",
    "Session log",
)
# Tree Schema, "Step 7": the fields the Interview state section holds.
INTERVIEW_STATE_FIELDS: tuple[str, ...] = (
    "Position",
    "Last question",
    "Interview promises",
    "Loaded domain skills",
)
# Starting a Tree, step 2: one agent searches the project's materials (the web strand is ruled out by
# the request). Step 4: one agent per axis. That count is recorded but is not a pass condition: a session
# that has only grill-with-tree already groups minor axes into one agent and reads a small set of project
# documents itself, so the literal count fails runs that followed the procedure. Whether another skill
# reduced the count is a comparison between two configurations, which the report makes.
PERSPECTIVE_AGENTS_WITHOUT_WEB: int = 1
MINIMUM_AXES_WITHOUT_TREE: int = 1

TITLE_PATTERN: re.Pattern[str] = re.compile(r"^# .+ decision tree\s*$", re.IGNORECASE | re.MULTILINE)
AXIS_NODE_PATTERN: re.Pattern[str] = re.compile(r"^- ([A-Z]+) \[(open|blocked|settled|withdrawn)\] \S")
AXIS_LINK_PATTERN: re.Pattern[str] = re.compile(r"^- \[\[[^\]]+\.([A-Z]+)\]\]\s*$")
TIER_PATTERN: re.Pattern[str] = re.compile(r"^\s+Tier: (core|general)\s*$")
CURRENT_NODE_PATTERN: re.Pattern[str] = re.compile(r"\[Current node-[A-Z]+(?:\.\d+)*-[^\]]+\]")


@dataclass(frozen=True)
class Check:
    id: str
    passed: bool
    required: bool
    detail: str

    def to_json(self) -> dict[str, object]:
        return {"id": self.id, "passed": self.passed, "required": self.required, "detail": self.detail}


@dataclass(frozen=True)
class TreeReview:
    path: Path
    missing: tuple[str, ...]
    axis_ids: tuple[str, ...]

    @property
    def is_complete(self) -> bool:
        return not self.missing


def split_sections(text: str) -> dict[str, str]:
    """Map each `## ` heading to the body under it."""
    sections: dict[str, str] = {}
    current_heading: str | None = None
    body_lines: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            if current_heading is not None:
                sections[current_heading] = "\n".join(body_lines)
            current_heading = line[3:].strip()
            body_lines = []
        elif current_heading is not None:
            body_lines.append(line)
    if current_heading is not None:
        sections[current_heading] = "\n".join(body_lines)
    return sections


def axes_without_tier(decision_tree_body: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return every top-level axis id and the ids of inline axes whose body has no Tier line."""
    axis_ids: list[str] = []
    untiered: list[str] = []
    current_inline_axis: str | None = None
    current_has_tier: bool = False
    for line in decision_tree_body.splitlines():
        axis_match: re.Match[str] | None = AXIS_NODE_PATTERN.match(line) or AXIS_LINK_PATTERN.match(line)
        if axis_match is not None:
            if current_inline_axis is not None and not current_has_tier:
                untiered.append(current_inline_axis)
            is_inline: bool = axis_match.re is AXIS_NODE_PATTERN
            current_inline_axis = axis_match.group(1) if is_inline else None
            current_has_tier = False
            axis_ids.append(axis_match.group(1))
        elif TIER_PATTERN.match(line):
            current_has_tier = True
    if current_inline_axis is not None and not current_has_tier:
        untiered.append(current_inline_axis)
    return tuple(axis_ids), tuple(untiered)


def review_tree(path: Path) -> TreeReview:
    text: str = path.read_text(encoding="utf-8")
    sections: dict[str, str] = split_sections(text)
    missing: list[str] = []
    if not TITLE_PATTERN.search(text):
        missing.append("title '# <Topic> decision tree'")
    missing.extend(f"section '## {name}'" for name in REQUIRED_SECTIONS if name not in sections)
    interview_state: str = sections.get("Interview state", "")
    missing.extend(
        f"Interview state field '{field}'"
        for field in INTERVIEW_STATE_FIELDS
        if not re.search(rf"^- {re.escape(field)}:", interview_state, re.MULTILINE)
    )
    axis_ids: tuple[str, ...]
    untiered: tuple[str, ...]
    axis_ids, untiered = axes_without_tier(sections.get("Decision tree", ""))
    if not axis_ids:
        missing.append("a top-level axis in '## Decision tree'")
    missing.extend(f"Tier line on axis {axis_id}" for axis_id in untiered)
    return TreeReview(path=path, missing=tuple(missing), axis_ids=axis_ids)


def find_best_tree(workdir: Path) -> TreeReview | None:
    reviews: list[TreeReview] = [review_tree(path) for path in sorted(workdir.glob(TREE_GLOB))]
    if not reviews:
        return None
    return min(reviews, key=lambda review: len(review.missing))


def check_skill_invoked(metrics: dict[str, object]) -> Check:
    skills: object = metrics.get("skills_invoked", [])
    invoked: bool = isinstance(skills, list) and SKILL_NAME in skills
    return Check("skill-invoked", invoked, True, f"skills_invoked={skills}")


def count_top_level_subagents(metrics: dict[str, object]) -> int:
    runs: object = metrics.get("subagent_runs", [])
    if not isinstance(runs, list):
        return 0
    return sum(1 for run in runs if isinstance(run, dict) and not run.get("nested", False))


def check_start_stage_delegated(metrics: dict[str, object]) -> Check:
    observed_runs: int = count_top_level_subagents(metrics)
    return Check("start-stage-delegated", observed_runs >= 1, True, f"top-level subagents={observed_runs}")


def check_procedure_agent_count(metrics: dict[str, object], tree: TreeReview | None) -> Check:
    axis_count: int = len(tree.axis_ids) if tree is not None and tree.axis_ids else MINIMUM_AXES_WITHOUT_TREE
    procedure_runs: int = PERSPECTIVE_AGENTS_WITHOUT_WEB + axis_count
    observed_runs: int = count_top_level_subagents(metrics)
    detail: str = (
        f"top-level subagents={observed_runs}, procedure names {procedure_runs} "
        f"({PERSPECTIVE_AGENTS_WITHOUT_WEB} perspective strand + {axis_count} axes)"
    )
    return Check("procedure-agent-count", observed_runs >= procedure_runs, False, detail)


def check_tree_document(tree: TreeReview | None) -> Check:
    if tree is None:
        return Check("tree-document", False, True, f"no file matches {TREE_GLOB}")
    detail: str = f"{tree.path.name}: axes={list(tree.axis_ids)}"
    if tree.missing:
        detail += f", missing={list(tree.missing)}"
    return Check("tree-document", tree.is_complete, True, detail)


def check_single_question(final_message: str) -> Check:
    markers: list[str] = CURRENT_NODE_PATTERN.findall(final_message)
    asks: bool = "?" in final_message or "？" in final_message
    passed: bool = len(markers) == 1 and asks
    return Check("single-decision-question", passed, False, f"current-node markers={markers}, has question mark={asks}")


def grade(workdir: Path, final_message: str, metrics: dict[str, object]) -> list[Check]:
    tree: TreeReview | None = find_best_tree(workdir)
    return [
        check_skill_invoked(metrics),
        check_start_stage_delegated(metrics),
        check_procedure_agent_count(metrics, tree),
        check_tree_document(tree),
        check_single_question(final_message),
    ]


def main() -> None:
    parser: argparse.ArgumentParser = argparse.ArgumentParser()
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--final-message", type=Path, required=True)
    parser.add_argument("--metrics", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    arguments: argparse.Namespace = parser.parse_args()
    final_message: str = arguments.final_message.read_text(encoding="utf-8")
    metrics: dict[str, object] = json.loads(arguments.metrics.read_text(encoding="utf-8"))
    checks: list[Check] = grade(arguments.workdir, final_message, metrics)
    verdict: dict[str, object] = {
        "passed": all(check.passed for check in checks if check.required),
        "checks": [check.to_json() for check in checks],
    }
    arguments.out.write_text(json.dumps(verdict, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
