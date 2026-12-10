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
        return create_run_workspace(
            root=self.root / "work" / name,
            files_dir=self.files_dir,
            fixture_skills=(self.fixture_skill,),
            snapshot=self.snapshot,
            skill_package_dir=make_skill_package(self.root / name) if with_skill else None,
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

    def test_removal_leaves_nothing(self) -> None:
        workspace: RunWorkspace = self.create("run", with_skill=True)

        remove_run_workspace(workspace)

        self.assertFalse(workspace.root.exists())


if __name__ == "__main__":
    unittest.main()
