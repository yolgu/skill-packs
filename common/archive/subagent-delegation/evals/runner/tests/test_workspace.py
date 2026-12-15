import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from delegation_eval.cases import FixtureSkill
from delegation_eval.config_snapshot import ConfigSnapshot, take_config_snapshot
from delegation_eval.workspace import (
    RunWorkspace,
    TreeRestoreError,
    create_run_workspace,
    read_tree_changes,
    read_tree_status,
    remove_run_workspace,
    restore_work_tree,
)
from delegation_eval.prior_conversation import PriorConversation
from tests.support import (
    EVALUATED_SKILL_NAME,
    make_case,
    make_config_source,
    make_debugging_conversation,
    make_prior_conversation,
    make_skill_package,
)


class WorkspaceTest(unittest.TestCase):
    def setUp(self) -> None:
        self._scratch: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
        self.addCleanup(self._scratch.cleanup)
        self.root: Path = Path(self._scratch.name).resolve()
        self.snapshot: ConfigSnapshot = take_config_snapshot(
            make_config_source(self.root), self.root / "snapshots", EVALUATED_SKILL_NAME
        )
        self.files_dir: Path = self.root / "case" / "files"
        (self.files_dir / "src").mkdir(parents=True)
        (self.files_dir / "src" / "app.py").write_text("VALUE: int = 1\n", encoding="utf-8")
        template_dir: Path = self.root / "case" / "skill-templates" / "coordinator"
        (template_dir / "references").mkdir(parents=True)
        (template_dir / "SKILL.template.md").write_text("# Coordinator\n", encoding="utf-8")
        (template_dir / "references" / "researcher.md").write_text("Research.\n", encoding="utf-8")
        self.fixture_skill: FixtureSkill = FixtureSkill(template_dir=template_dir, skill_name="coordinator")

    def create(self, name: str, with_skill: bool) -> RunWorkspace:
        return self.create_with_package(name, make_skill_package(self.root / name) if with_skill else None)

    def create_with_package(self, name: str, skill_package_dir: Path | None) -> RunWorkspace:
        return create_run_workspace(
            root=self.root / "work" / name,
            files_dir=self.files_dir,
            fixture_skills=(self.fixture_skill,),
            snapshot=self.snapshot,
            skill_package_dir=skill_package_dir,
            prior_conversation=None,
        )

    def test_the_work_tree_starts_as_one_clean_commit_of_the_case_files(self) -> None:
        workspace: RunWorkspace = self.create("run", with_skill=False)

        commit_count: str = subprocess.run(
            ["git", "rev-list", "--count", "HEAD"], cwd=workspace.tree_dir, capture_output=True, text=True, check=True
        ).stdout.strip()
        self.assertEqual(commit_count, "1")
        self.assertEqual(read_tree_status(workspace.tree_dir), "")
        self.assertEqual((workspace.tree_dir / "src" / "app.py").read_text(encoding="utf-8"), "VALUE: int = 1\n")

    def test_a_fixture_skill_appears_only_in_the_work_tree_under_its_discoverable_name(self) -> None:
        workspace: RunWorkspace = self.create("run", with_skill=False)
        skill_dir: Path = workspace.tree_dir / ".claude" / "skills" / "coordinator"

        self.assertEqual((skill_dir / "SKILL.md").read_text(encoding="utf-8"), "# Coordinator\n")
        self.assertTrue((skill_dir / "references" / "researcher.md").is_file())
        self.assertFalse((skill_dir / "SKILL.template.md").exists())
        self.assertFalse((self.files_dir / ".claude").exists())

    def test_the_evaluated_skill_is_installed_only_when_asked_and_without_its_evaluation_material(self) -> None:
        with_skill: RunWorkspace = self.create("with", with_skill=True)
        without_skill: RunWorkspace = self.create("without", with_skill=False)
        installed: Path = with_skill.config_dir / "skills" / EVALUATED_SKILL_NAME

        self.assertTrue((installed / "SKILL.md").is_file())
        self.assertFalse((installed / "evals").exists())
        self.assertFalse((without_skill.config_dir / "skills" / EVALUATED_SKILL_NAME).exists())
        self.assertTrue((without_skill.config_dir / "skills" / "using-superpowers" / "SKILL.md").is_file())

    def test_the_installed_skill_is_named_by_its_content_and_not_by_its_evaluation_material(self) -> None:
        first: RunWorkspace = self.create("first", with_skill=True)
        same_content: RunWorkspace = self.create("same", with_skill=True)
        changed_evals_dir: Path = make_skill_package(self.root / "evals-changed")
        (changed_evals_dir / "evals" / "cases" / "answer-key.json").write_text('{"changed": true}', encoding="utf-8")
        changed_skill_dir: Path = make_skill_package(self.root / "skill-changed")
        (changed_skill_dir / "SKILL.md").write_text("# Skill under evaluation, revised\n", encoding="utf-8")

        self.assertIsNotNone(first.evaluated_skill_id)
        self.assertEqual(same_content.evaluated_skill_id, first.evaluated_skill_id)
        self.assertEqual(self.create_with_package("evals", changed_evals_dir).evaluated_skill_id, first.evaluated_skill_id)
        self.assertNotEqual(self.create_with_package("skill", changed_skill_dir).evaluated_skill_id, first.evaluated_skill_id)
        self.assertIsNone(self.create("without", with_skill=False).evaluated_skill_id)

    def test_changes_cover_edits_and_new_files(self) -> None:
        workspace: RunWorkspace = self.create("run", with_skill=False)
        (workspace.tree_dir / "src" / "app.py").write_text("VALUE: int = 2\n", encoding="utf-8")
        (workspace.tree_dir / "notes.md").write_text("new\n", encoding="utf-8")
        (workspace.tree_dir / "src" / "__pycache__").mkdir()
        (workspace.tree_dir / "src" / "__pycache__" / "app.cpython-314.pyc").write_bytes(b"\x00compiled")

        status: str = read_tree_status(workspace.tree_dir)
        changes: str = read_tree_changes(workspace)

        self.assertIn(" M src/app.py", status)
        self.assertIn("?? notes.md", status)
        self.assertIn("+VALUE: int = 2", changes)
        self.assertIn("+new", changes)
        self.assertNotIn("__pycache__", changes)

    def test_a_run_without_case_files_gets_an_empty_tree(self) -> None:
        workspace: RunWorkspace = create_run_workspace(
            root=self.root / "work" / "empty", files_dir=None, fixture_skills=(), snapshot=self.snapshot, skill_package_dir=None,
            prior_conversation=None,
        )

        self.assertEqual([path.name for path in workspace.tree_dir.iterdir()], [".git"])

    def create_after_a_conversation(self) -> RunWorkspace:
        case_dir: Path = make_case(self.root / "cases", "rewrite", "noop").directory
        conversation: PriorConversation = make_prior_conversation(case_dir)
        return create_run_workspace(
            root=self.root / "work" / "resumed", files_dir=case_dir / "files", fixture_skills=(), snapshot=self.snapshot,
            skill_package_dir=None, prior_conversation=conversation,
        )

    def committed(self, workspace: RunWorkspace, path: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", "show", f"HEAD:{path}"], cwd=workspace.tree_dir, capture_output=True, text=True, check=False)

    def test_what_a_prior_conversation_wrote_is_uncommitted_work_on_top_of_the_earlier_tree(self) -> None:
        workspace: RunWorkspace = self.create_after_a_conversation()

        self.assertEqual(self.committed(workspace, "README.md").stdout, "An older project.\n")
        self.assertNotEqual(self.committed(workspace, "notes/plan.md").returncode, 0)
        self.assertEqual((workspace.tree_dir / "README.md").read_text(encoding="utf-8"), "A tiny project.\n")
        self.assertEqual((workspace.tree_dir / "notes" / "plan.md").read_text(encoding="utf-8"), "Plan.\n")
        self.assertEqual(read_tree_status(workspace.tree_dir).splitlines(), [" M README.md", "?? notes/"])

    def test_edited_files_and_files_a_command_created_are_uncommitted_work_too(self) -> None:
        case_dir: Path = make_case(self.root / "cases", "debug", "noop").directory
        workspace: RunWorkspace = create_run_workspace(
            root=self.root / "work" / "debugged", files_dir=case_dir / "files", fixture_skills=(), snapshot=self.snapshot,
            skill_package_dir=None, prior_conversation=make_debugging_conversation(case_dir),
        )

        self.assertEqual(self.committed(workspace, "config.ini").stdout, "mode = slow\nretries = 3\n")
        self.assertNotEqual(self.committed(workspace, "logs/run.log").returncode, 0)
        self.assertEqual((workspace.tree_dir / "config.ini").read_text(encoding="utf-8"), "mode = fast\nretries = 3\n")
        self.assertEqual(read_tree_status(workspace.tree_dir).splitlines(), [" M config.ini", "?? logs/"])

    def test_changes_leave_out_what_the_prior_conversation_wrote(self) -> None:
        workspace: RunWorkspace = self.create_after_a_conversation()
        (workspace.tree_dir / "README.md").write_text("A tiny project.\nReviewed.\n", encoding="utf-8")
        (workspace.tree_dir / "findings.json").write_text("[]\n", encoding="utf-8")

        changes: str = read_tree_changes(workspace)

        self.assertIn("+Reviewed.", changes)
        self.assertIn("findings.json", changes)
        self.assertNotIn("An older project.", changes)
        self.assertNotIn("plan.md", changes)

    def test_a_tree_rebuilt_from_its_changes_matches_the_tree_the_run_left(self) -> None:
        workspace: RunWorkspace = self.create("run", with_skill=False)
        tree_dir: Path = workspace.tree_dir
        (tree_dir / "src" / "app.py").write_text("VALUE: int = 2\n", encoding="utf-8")
        (tree_dir / ".claude" / "skills" / "coordinator" / "references" / "researcher.md").unlink()
        (tree_dir / "docs" / "deep").mkdir(parents=True)
        (tree_dir / "docs" / "deep" / "notes.md").write_text("new\n", encoding="utf-8")
        (tree_dir / "docs" / "empty.txt").write_text("", encoding="utf-8")
        (tree_dir / "logo.png").write_bytes(bytes(range(256)) * 4)
        (tree_dir / "run.sh").write_text("#!/bin/sh\n", encoding="utf-8")
        os.chmod(tree_dir / "run.sh", 0o755)
        (tree_dir / "src" / "__pycache__").mkdir()
        (tree_dir / "src" / "__pycache__" / "app.cpython-314.pyc").write_bytes(b"\x00compiled")
        changes_file, status_file = self.write_changes(workspace)

        restored_dir: Path = self.root / "restored" / "tree"
        restore_work_tree(restored_dir, self.files_dir, (self.fixture_skill,), None, changes_file, status_file)

        expected: dict[str, tuple[bytes, bool]] = tree_contents(tree_dir)
        del expected["src/__pycache__/app.cpython-314.pyc"]
        self.assertEqual(tree_contents(restored_dir), expected)

    def test_a_tree_after_a_prior_conversation_is_rebuilt_with_the_conversation_and_the_run_changes(self) -> None:
        case_dir: Path = make_case(self.root / "cases", "rewrite", "noop").directory
        conversation: PriorConversation = make_prior_conversation(case_dir)
        workspace: RunWorkspace = create_run_workspace(
            root=self.root / "work" / "resumed", files_dir=case_dir / "files", fixture_skills=(), snapshot=self.snapshot,
            skill_package_dir=None, prior_conversation=conversation,
        )
        (workspace.tree_dir / "README.md").write_text("A tiny project.\nReviewed.\n", encoding="utf-8")
        (workspace.tree_dir / "notes" / "plan.md").unlink()
        (workspace.tree_dir / "findings.json").write_text("[]\n", encoding="utf-8")
        changes_file, status_file = self.write_changes(workspace)

        restored_dir: Path = self.root / "restored" / "tree"
        restore_work_tree(restored_dir, case_dir / "files", (), conversation, changes_file, status_file)

        self.assertEqual(tree_contents(restored_dir), tree_contents(workspace.tree_dir))
        self.assertEqual(self.committed_in(restored_dir, "README.md").stdout, "An older project.\n")

    def test_a_run_that_changed_nothing_is_rebuilt_as_the_tree_it_started_from(self) -> None:
        workspace: RunWorkspace = self.create("run", with_skill=False)
        changes_file, status_file = self.write_changes(workspace)

        restored_dir: Path = self.root / "restored" / "tree"
        restore_work_tree(restored_dir, self.files_dir, (self.fixture_skill,), None, changes_file, status_file)

        self.assertEqual(changes_file.read_text(encoding="utf-8"), "")
        self.assertEqual(tree_contents(restored_dir), tree_contents(workspace.tree_dir))

    def test_changes_that_do_not_fit_the_case_files_any_more_are_refused(self) -> None:
        workspace: RunWorkspace = self.create("run", with_skill=False)
        (workspace.tree_dir / "src" / "app.py").write_text("VALUE: int = 2\n", encoding="utf-8")
        changes_file, status_file = self.write_changes(workspace)
        (self.files_dir / "src" / "app.py").write_text("VALUE: int = 7\n", encoding="utf-8")

        with self.assertRaises(TreeRestoreError) as raised:
            restore_work_tree(
                self.root / "restored" / "tree", self.files_dir, (self.fixture_skill,), None, changes_file, status_file
            )

        self.assertIn("src/app.py", str(raised.exception))

    def test_a_tree_whose_case_gained_a_prior_conversation_since_the_run_is_refused(self) -> None:
        case_dir: Path = make_case(self.root / "cases", "review", "noop").directory
        workspace: RunWorkspace = create_run_workspace(
            root=self.root / "work" / "plain", files_dir=case_dir / "files", fixture_skills=(), snapshot=self.snapshot,
            skill_package_dir=None, prior_conversation=None,
        )
        (workspace.tree_dir / "findings.json").write_text("[]\n", encoding="utf-8")
        changes_file, status_file = self.write_changes(workspace)
        conversation_added_later: PriorConversation = make_prior_conversation(case_dir)

        with self.assertRaises(TreeRestoreError) as raised:
            restore_work_tree(
                self.root / "restored" / "tree", case_dir / "files", (), conversation_added_later, changes_file, status_file
            )

        self.assertIn("README.md", str(raised.exception))

    def write_changes(self, workspace: RunWorkspace) -> tuple[Path, Path]:
        """Store the run's status and changes in the order a live run does."""
        status_file: Path = self.root / f"{workspace.root.name}.status.txt"
        status_file.write_text(read_tree_status(workspace.tree_dir), encoding="utf-8")
        changes_file: Path = self.root / f"{workspace.root.name}.patch"
        changes_file.write_text(read_tree_changes(workspace), encoding="utf-8")
        return changes_file, status_file

    def committed_in(self, tree_dir: Path, path: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", "show", f"HEAD:{path}"], cwd=tree_dir, capture_output=True, text=True, check=False)

    def test_removal_leaves_nothing(self) -> None:
        workspace: RunWorkspace = self.create("run", with_skill=True)

        remove_run_workspace(workspace)

        self.assertFalse(workspace.root.exists())


def tree_contents(tree_dir: Path) -> dict[str, tuple[bytes, bool]]:
    """Every file outside git's own folder, with its bytes and whether it is executable."""
    contents: dict[str, tuple[bytes, bool]] = {}
    for path in sorted(tree_dir.rglob("*")):
        relative: Path = path.relative_to(tree_dir)
        if path.is_file() and relative.parts[0] != ".git":
            contents[relative.as_posix()] = (path.read_bytes(), os.access(path, os.X_OK))
    return contents


if __name__ == "__main__":
    unittest.main()
