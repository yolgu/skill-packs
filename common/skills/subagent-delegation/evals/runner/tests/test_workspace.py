import subprocess
import tempfile
import unittest
from pathlib import Path

from delegation_eval.cases import FixtureSkill
from delegation_eval.config_snapshot import ConfigSnapshot, take_config_snapshot
from delegation_eval.workspace import (
    RunWorkspace,
    create_run_workspace,
    read_tree_changes,
    read_tree_status,
    remove_run_workspace,
)
from tests.support import EVALUATED_SKILL_NAME, make_config_source, make_skill_package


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
        return create_run_workspace(
            root=self.root / "work" / name,
            files_dir=self.files_dir,
            fixture_skills=(self.fixture_skill,),
            snapshot=self.snapshot,
            skill_package_dir=make_skill_package(self.root / name) if with_skill else None,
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

    def test_changes_cover_edits_and_new_files(self) -> None:
        workspace: RunWorkspace = self.create("run", with_skill=False)
        (workspace.tree_dir / "src" / "app.py").write_text("VALUE: int = 2\n", encoding="utf-8")
        (workspace.tree_dir / "notes.md").write_text("new\n", encoding="utf-8")
        (workspace.tree_dir / "src" / "__pycache__").mkdir()
        (workspace.tree_dir / "src" / "__pycache__" / "app.cpython-314.pyc").write_bytes(b"\x00compiled")

        status: str = read_tree_status(workspace.tree_dir)
        changes: str = read_tree_changes(workspace.tree_dir)

        self.assertIn(" M src/app.py", status)
        self.assertIn("?? notes.md", status)
        self.assertIn("+VALUE: int = 2", changes)
        self.assertIn("+new", changes)
        self.assertNotIn("__pycache__", changes)

    def test_a_run_without_case_files_gets_an_empty_tree(self) -> None:
        workspace: RunWorkspace = create_run_workspace(
            root=self.root / "work" / "empty", files_dir=None, fixture_skills=(), snapshot=self.snapshot, skill_package_dir=None
        )

        self.assertEqual([path.name for path in workspace.tree_dir.iterdir()], [".git"])

    def test_removal_leaves_nothing(self) -> None:
        workspace: RunWorkspace = self.create("run", with_skill=True)

        remove_run_workspace(workspace)

        self.assertFalse(workspace.root.exists())


if __name__ == "__main__":
    unittest.main()
