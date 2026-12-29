"""The skill's documents agree with the scripts: label and section names, tree examples, and links."""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

SCRIPTS_DIR: Path = Path(__file__).resolve().parent.parent
SKILL_DIR: Path = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))

import decision_tree as dt  # noqa: E402  (the script lives one folder up and is not a package)
import tree_core  # noqa: E402

TREE_SCHEMA: Path = SKILL_DIR / "references" / "core" / "tree-schema.md"
DOCUMENTS: list[Path] = [SKILL_DIR / "SKILL.md", *sorted((SKILL_DIR / "references").rglob("*.md"))]

LABEL_TABLE_HEADER: str = "| Concept | Label |"
INLINE_CODE: re.Pattern[str] = re.compile(r"`([^`]+)`")
MARKDOWN_LINK_TARGET: re.Pattern[str] = re.compile(r"\]\((?P<target>[^)\s]+)\)")
FILE_NAME_LINE: re.Pattern[str] = re.compile(r"`(?P<name>[^`]+\.md)`:\s*$")
DEFAULT_TREE_NAME: str = "example-decision-tree.md"
EXAMPLE_DATE: str = "2026-11-22"


@dataclass(frozen=True)
class CodeBlock:
    """A fenced block of a document, with the file name the document gives it on the line before, if any."""

    document: Path
    language: str
    lines: list[str]
    file_name: str | None

    def holds_a_decision(self) -> bool:
        return any(tree_core.NODE_LINE.match(line) for line in self.lines)


def code_blocks(document: Path) -> list[CodeBlock]:
    blocks: list[CodeBlock] = []
    last_text_line: str = ""
    open_fence: str | None = None
    language: str = ""
    file_name: str | None = None
    lines: list[str] = []
    for line in document.read_text(encoding="utf-8").splitlines():
        fence_match: re.Match[str] | None = tree_core.CODE_FENCE.match(line)
        if open_fence is None and fence_match is not None:
            open_fence = fence_match.group("fence")
            language = line.strip()[len(open_fence):].strip()
            name_match: re.Match[str] | None = FILE_NAME_LINE.search(last_text_line)
            file_name = name_match.group("name") if name_match is not None else None
            lines = []
        elif open_fence is not None and tree_core.closes_fence(line, open_fence):
            blocks.append(CodeBlock(document, language, lines, file_name))
            open_fence = None
            last_text_line = ""
        elif open_fence is not None:
            lines.append(line)
        elif line.strip():
            last_text_line = line
    return blocks


def lines_outside_code_blocks(document: Path) -> list[str]:
    kept: list[str] = []
    open_fence: str | None = None
    for line in document.read_text(encoding="utf-8").splitlines():
        fence_match: re.Match[str] | None = tree_core.CODE_FENCE.match(line)
        if open_fence is None and fence_match is not None:
            open_fence = fence_match.group("fence")
        elif open_fence is not None and tree_core.closes_fence(line, open_fence):
            open_fence = None
        elif open_fence is None:
            kept.append(line)
    return kept


def label_table_labels() -> list[str]:
    """Every label written in the Label column of the Tree Schema's label table."""
    lines: list[str] = TREE_SCHEMA.read_text(encoding="utf-8").splitlines()
    start: int = lines.index(LABEL_TABLE_HEADER) + 2
    labels: list[str] = []
    for line in lines[start:]:
        if not line.startswith("|"):
            break
        label_cell: str = line.strip().strip("|").split("|", 1)[1]
        labels.extend(INLINE_CODE.findall(label_cell))
    return labels


class LabelNamesTest(unittest.TestCase):
    def test_the_label_table_holds_every_label_the_scripts_look_for(self) -> None:
        labels: list[str] = label_table_labels()

        for stem in dt.DATED_LABEL_STEMS:
            with self.subTest(label=stem):
                self.assertTrue(any(label.startswith(f"{stem} (<date>") for label in labels))
        self.assertIn(dt.UNCONFIRMED_INTERPRETATION_LABEL, labels)
        self.assertTrue(any(label.startswith(f"{tree_core.PREREQUISITE_LABEL} <ID>") for label in labels))
        for tier in tree_core.TIERS:
            with self.subTest(tier=tier):
                self.assertIn(f"{tree_core.TIER_LABEL} {tier}", labels)

    def test_every_label_in_the_table_is_written_in_a_form_check_accepts(self) -> None:
        for label in label_table_labels():
            with self.subTest(label=label):
                self.assertIsNone(dt.label_problem(label.replace("<date>", EXAMPLE_DATE)))

    def test_the_tree_document_example_has_the_sections_the_scripts_read_in_their_order(self) -> None:
        template: CodeBlock = next(block for block in code_blocks(TREE_SCHEMA) if block.language == "markdown" and block.lines[0].startswith("# "))

        headings: list[str] = [line[3:].strip() for line in template.lines if line.startswith("## ")]

        self.assertEqual(headings, list(tree_core.SECTION_TITLES))
        self.assertTrue(any(tree_core.POSITION_LINE.match(line) for line in template.lines))

    def test_statuses_and_split_file_fields_are_named_in_the_tree_schema(self) -> None:
        schema_names: set[str] = {name for line in lines_outside_code_blocks(TREE_SCHEMA) for name in INLINE_CODE.findall(line)}

        for name in [status.value for status in tree_core.Status] + list(tree_core.SPLIT_FILE_FIELDS):
            with self.subTest(name=name):
                self.assertIn(name, schema_names)


class TreeExampleTest(unittest.TestCase):
    def test_every_tree_example_in_the_documents_passes_check(self) -> None:
        checked: int = 0
        for document in DOCUMENTS:
            examples: list[CodeBlock] = [block for block in code_blocks(document) if block.language == "markdown" and block.holds_a_decision()]
            named: list[CodeBlock] = [block for block in examples if block.file_name is not None]
            groups: list[list[CodeBlock]] = [[block] for block in examples if block.file_name is None] + ([named] if named else [])
            for group in groups:
                with self.subTest(document=document.name, example=group[0].lines[0]), tempfile.TemporaryDirectory() as folder:
                    for block in group:
                        path: Path = Path(folder) / (block.file_name or DEFAULT_TREE_NAME)
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_text("\n".join(block.lines) + "\n", encoding="utf-8")
                    for trunk in sorted(Path(folder).glob("*.md")):
                        findings: list[dt.Finding] = dt.check_findings(dt.TreeReader().read(trunk))
                        self.assertEqual([f"{finding.code}: {finding.message}" for finding in findings], [])
                        checked += 1

        self.assertGreaterEqual(checked, 3)

    def test_the_split_file_example_is_read_as_one_tree(self) -> None:
        named: list[CodeBlock] = [block for block in code_blocks(TREE_SCHEMA) if block.file_name is not None]
        with tempfile.TemporaryDirectory() as folder:
            for block in named:
                path: Path = Path(folder) / block.file_name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("\n".join(block.lines) + "\n", encoding="utf-8")
            trunks: list[Path] = sorted(Path(folder).glob("*.md"))
            tree: dt.DecisionTree = dt.TreeReader().read(trunks[0])

        self.assertEqual(len(trunks), 1)
        self.assertEqual(len(tree.files), 2)
        self.assertEqual([axis.node_id for axis in tree.axes()], ["A", "B"])


class LinkTest(unittest.TestCase):
    def test_every_relative_link_in_the_documents_opens_a_file(self) -> None:
        checked: int = 0
        for document in DOCUMENTS:
            for line in lines_outside_code_blocks(document):
                for link_match in MARKDOWN_LINK_TARGET.finditer(INLINE_CODE.sub("", line)):
                    target: str = link_match.group("target").split("#", 1)[0]
                    if not target or "://" in target:
                        continue
                    with self.subTest(document=document.name, target=target):
                        self.assertTrue((document.parent / target).is_file())
                    checked += 1

        self.assertGreater(checked, 0)


if __name__ == "__main__":
    unittest.main()
