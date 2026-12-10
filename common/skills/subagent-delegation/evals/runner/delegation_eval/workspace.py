"""Builds the isolated folders one run works in, and removes them afterwards."""

import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from delegation_eval.cases import FIXTURE_SKILL_TEMPLATE_FILE, SKILL_FILE_NAME, FixtureSkill
from delegation_eval.config_snapshot import SKILLS_DIR_NAME, ConfigSnapshot, materialize_config
from delegation_eval.prior_conversation import PriorConversation

PROJECT_SKILLS_PATH: Path = Path(".claude") / "skills"
SKILL_PACKAGE_EXCLUDED_NAMES: frozenset[str] = frozenset({"evals", "__pycache__", ".DS_Store"})
GIT_TIMEOUT_SECONDS: int = 60
# Running the tests leaves compiled bytecode behind; it is not a change the run made to the work.
BYTECODE_CACHE_EXCLUSION: str = ":(exclude,glob)**/__pycache__/**"
GIT_IDENTITY_OPTIONS: tuple[str, ...] = (
    "-c", "user.name=delegation-eval",
    "-c", "user.email=delegation-eval@example.invalid",
    "-c", "commit.gpgsign=false",
)


@dataclass(frozen=True)
class RunWorkspace:
    root: Path
    tree_dir: Path
    config_dir: Path
    temp_dir: Path
    start_tree_id: str


def create_run_workspace(
    root: Path,
    files_dir: Path | None,
    fixture_skills: Sequence[FixtureSkill],
    snapshot: ConfigSnapshot,
    skill_package_dir: Path | None,
    prior_conversation: PriorConversation | None,
) -> RunWorkspace:
    """Lay out a fresh work tree and configuration folder.

    `skill_package_dir` is the evaluated skill; pass it only for an arm that includes the skill.
    With a `prior_conversation`, what its turns wrote is left in the tree as uncommitted work.
    """
    tree_dir: Path = root / "tree"
    config_dir: Path = root / "config"
    temp_dir: Path = root / "tmp"
    root.mkdir(parents=True)
    temp_dir.mkdir()
    if files_dir is None:
        tree_dir.mkdir()
    else:
        shutil.copytree(files_dir, tree_dir, symlinks=True)
    for fixture_skill in fixture_skills:
        _place_fixture_skill(fixture_skill, tree_dir)
    if prior_conversation is None:
        _commit_initial_state(tree_dir)
    else:
        _commit_state_before(prior_conversation, tree_dir)

    materialize_config(snapshot, config_dir)
    if skill_package_dir is not None:
        shutil.copytree(
            skill_package_dir,
            config_dir / SKILLS_DIR_NAME / skill_package_dir.name,
            ignore=shutil.ignore_patterns(*SKILL_PACKAGE_EXCLUDED_NAMES),
        )
    return RunWorkspace(
        root=root, tree_dir=tree_dir, config_dir=config_dir, temp_dir=temp_dir,
        start_tree_id=_name_current_content(tree_dir),
    )


def remove_run_workspace(workspace: RunWorkspace) -> None:
    shutil.rmtree(workspace.root, ignore_errors=True)


def read_tree_changes(workspace: RunWorkspace) -> str:
    """Everything the run changed in the work tree, as a patch against the content it started from."""
    _git(workspace.tree_dir, "add", "--all")
    return _git(workspace.tree_dir, "diff", "--cached", workspace.start_tree_id, "--", ".", BYTECODE_CACHE_EXCLUSION)


def read_tree_status(tree_dir: Path) -> str:
    return _git(tree_dir, "status", "--porcelain")


def _place_fixture_skill(fixture_skill: FixtureSkill, tree_dir: Path) -> None:
    """Give the template the name and path under which the harness discovers a project skill."""
    skill_dir: Path = tree_dir / PROJECT_SKILLS_PATH / fixture_skill.skill_name
    shutil.copytree(fixture_skill.template_dir, skill_dir)
    (skill_dir / FIXTURE_SKILL_TEMPLATE_FILE).rename(skill_dir / SKILL_FILE_NAME)


def _commit_state_before(prior_conversation: PriorConversation, tree_dir: Path) -> None:
    """Commit the tree as it was before the conversation, then put back what the conversation changed."""
    for path in prior_conversation.changed_paths:
        file_before: Path | None = prior_conversation.file_before(path)
        if file_before is None:
            (tree_dir / path).unlink()
        else:
            shutil.copyfile(file_before, tree_dir / path)
    _commit_initial_state(tree_dir)
    for path in prior_conversation.changed_paths:
        shutil.copyfile(prior_conversation.file_after(path), tree_dir / path)


def _name_current_content(tree_dir: Path) -> str:
    """Name the tree's content, committed or not, so the run's own changes can be told apart from it later."""
    _git(tree_dir, "add", "--all")
    tree_id: str = _git(tree_dir, "write-tree").strip()
    _git(tree_dir, "reset", "--quiet")
    return tree_id


def _commit_initial_state(tree_dir: Path) -> None:
    _git(tree_dir, "init", "--quiet")
    _git(tree_dir, "add", "--all")
    _git(tree_dir, *GIT_IDENTITY_OPTIONS, "commit", "--quiet", "--allow-empty", "--message", "Initial state")


def _git(tree_dir: Path, *arguments: str) -> str:
    completed: subprocess.CompletedProcess[str] = subprocess.run(
        ["git", *arguments], cwd=tree_dir, capture_output=True, text=True, timeout=GIT_TIMEOUT_SECONDS, check=True
    )
    return completed.stdout
