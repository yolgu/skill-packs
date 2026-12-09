"""Builds the isolated folders one run works in, and removes them afterwards."""

import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from delegation_eval.cases import FIXTURE_SKILL_TEMPLATE_FILE, SKILL_FILE_NAME, FixtureSkill
from delegation_eval.config_snapshot import SKILLS_DIR_NAME, ConfigSnapshot, materialize_config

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


def create_run_workspace(
    root: Path,
    files_dir: Path | None,
    fixture_skills: Sequence[FixtureSkill],
    snapshot: ConfigSnapshot,
    skill_package_dir: Path | None,
) -> RunWorkspace:
    """Lay out a fresh work tree and configuration folder.

    `skill_package_dir` is the evaluated skill; pass it only for an arm that includes the skill.
    """
    workspace: RunWorkspace = RunWorkspace(
        root=root, tree_dir=root / "tree", config_dir=root / "config", temp_dir=root / "tmp"
    )
    root.mkdir(parents=True)
    workspace.temp_dir.mkdir()
    if files_dir is None:
        workspace.tree_dir.mkdir()
    else:
        shutil.copytree(files_dir, workspace.tree_dir, symlinks=True)
    for fixture_skill in fixture_skills:
        _place_fixture_skill(fixture_skill, workspace.tree_dir)
    _commit_initial_state(workspace.tree_dir)

    materialize_config(snapshot, workspace.config_dir)
    if skill_package_dir is not None:
        shutil.copytree(
            skill_package_dir,
            workspace.config_dir / SKILLS_DIR_NAME / skill_package_dir.name,
            ignore=shutil.ignore_patterns(*SKILL_PACKAGE_EXCLUDED_NAMES),
        )
    return workspace


def remove_run_workspace(workspace: RunWorkspace) -> None:
    shutil.rmtree(workspace.root, ignore_errors=True)


def read_tree_changes(tree_dir: Path) -> str:
    """Everything the run changed in the work tree, as a patch against the starting commit."""
    _git(tree_dir, "add", "--all")
    return _git(tree_dir, "diff", "--cached", "HEAD", "--", ".", BYTECODE_CACHE_EXCLUSION)


def read_tree_status(tree_dir: Path) -> str:
    return _git(tree_dir, "status", "--porcelain")


def _place_fixture_skill(fixture_skill: FixtureSkill, tree_dir: Path) -> None:
    """Give the template the name and path under which the harness discovers a project skill."""
    skill_dir: Path = tree_dir / PROJECT_SKILLS_PATH / fixture_skill.skill_name
    shutil.copytree(fixture_skill.template_dir, skill_dir)
    (skill_dir / FIXTURE_SKILL_TEMPLATE_FILE).rename(skill_dir / SKILL_FILE_NAME)


def _commit_initial_state(tree_dir: Path) -> None:
    _git(tree_dir, "init", "--quiet")
    _git(tree_dir, "add", "--all")
    _git(tree_dir, *GIT_IDENTITY_OPTIONS, "commit", "--quiet", "--allow-empty", "--message", "Initial state")


def _git(tree_dir: Path, *arguments: str) -> str:
    completed: subprocess.CompletedProcess[str] = subprocess.run(
        ["git", *arguments], cwd=tree_dir, capture_output=True, text=True, timeout=GIT_TIMEOUT_SECONDS, check=True
    )
    return completed.stdout
