"""Builds the isolated folders one run works in, removes them afterwards, and rebuilds a run's work tree from its stored changes."""

import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from delegation_eval.cases import FIXTURE_SKILL_TEMPLATE_FILE, SKILL_FILE_NAME, FixtureSkill
from delegation_eval.config_snapshot import SKILLS_DIR_NAME, ConfigSnapshot, content_identifier, materialize_config
from delegation_eval.prior_conversation import PriorConversation

PROJECT_SKILLS_PATH: Path = Path(".claude") / "skills"
SKILL_PACKAGE_EXCLUDED_NAMES: frozenset[str] = frozenset({"evals", "__pycache__", ".DS_Store"})
GIT_TIMEOUT_SECONDS: int = 60
# Running the tests leaves compiled bytecode behind; it is not a change the run made to the work.
BYTECODE_CACHE_FOLDER: str = "__pycache__"
BYTECODE_CACHE_EXCLUSION: str = f":(exclude,glob)**/{BYTECODE_CACHE_FOLDER}/**"
# `git status --porcelain` puts two status letters and a space before each path.
STATUS_CODE_WIDTH: int = 3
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
    # Names the content of the evaluated skill as this run has it installed; None when the arm leaves the skill out.
    evaluated_skill_id: str | None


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
    # A run that was interrupted leaves its folder behind; the next attempt starts from nothing.
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)
    temp_dir.mkdir()
    _lay_out_tree(tree_dir, files_dir, fixture_skills, prior_conversation)

    materialize_config(snapshot, config_dir)
    evaluated_skill_id: str | None = (
        None if skill_package_dir is None else _install_evaluated_skill(skill_package_dir, config_dir)
    )
    return RunWorkspace(
        root=root, tree_dir=tree_dir, config_dir=config_dir, temp_dir=temp_dir,
        start_tree_id=_name_current_content(tree_dir), evaluated_skill_id=evaluated_skill_id,
    )


def _install_evaluated_skill(skill_package_dir: Path, config_dir: Path) -> str:
    """Copy the evaluated skill into the run's configuration and name what was installed."""
    installed_dir: Path = config_dir / SKILLS_DIR_NAME / skill_package_dir.name
    shutil.copytree(skill_package_dir, installed_dir, ignore=shutil.ignore_patterns(*SKILL_PACKAGE_EXCLUDED_NAMES))
    return content_identifier(installed_dir)


def remove_run_workspace(workspace: RunWorkspace) -> None:
    shutil.rmtree(workspace.root, ignore_errors=True)


def read_tree_changes(workspace: RunWorkspace) -> str:
    """Everything the run changed in the work tree, as a patch against the content it started from.

    Binary files are written out in full so that `restore_work_tree` can put them back.
    """
    _git(workspace.tree_dir, "add", "--all")
    return _git(
        workspace.tree_dir, "diff", "--cached", "--binary", workspace.start_tree_id, "--", ".", BYTECODE_CACHE_EXCLUSION
    )


class TreeRestoreError(Exception):
    """A run's stored changes cannot be applied to the tree its case lays out now."""


def restore_work_tree(
    tree_dir: Path,
    files_dir: Path | None,
    fixture_skills: Sequence[FixtureSkill],
    prior_conversation: PriorConversation | None,
    changes_file: Path,
    status_file: Path,
) -> None:
    """Rebuild the work tree a run left from the changes and status `read_tree_changes` and `read_tree_status` stored.

    The tree is laid out from the case as it is now and the changes are applied on top. The
    result must show the stored status, or the case has changed in a way the changes cannot
    account for. What the stored changes leave out does not come back: files git ignores,
    compiled bytecode, and commits or staging the session made. A case file the run never
    touched that has been edited since passes unnoticed, since neither record names it.
    """
    _lay_out_tree(tree_dir, files_dir, fixture_skills, prior_conversation)
    try:
        _git(tree_dir, "apply", "--allow-empty", str(changes_file.resolve()))
    except subprocess.CalledProcessError as error:
        raise TreeRestoreError(f"stored changes do not apply: {error.stderr.strip()}") from error
    stored_status: list[str] = [
        line for line in status_file.read_text(encoding="utf-8").splitlines()
        if BYTECODE_CACHE_FOLDER not in Path(line[STATUS_CODE_WIDTH:]).parts
    ]
    rebuilt_status: list[str] = read_tree_status(tree_dir).splitlines()
    if rebuilt_status != stored_status:
        raise TreeRestoreError(
            f"the rebuilt tree's status {rebuilt_status} differs from the status the run left {stored_status}"
        )


def read_tree_status(tree_dir: Path) -> str:
    return _git(tree_dir, "status", "--porcelain")


def _lay_out_tree(
    tree_dir: Path,
    files_dir: Path | None,
    fixture_skills: Sequence[FixtureSkill],
    prior_conversation: PriorConversation | None,
) -> None:
    if files_dir is None:
        tree_dir.mkdir(parents=True)
    else:
        shutil.copytree(files_dir, tree_dir, symlinks=True)
    for fixture_skill in fixture_skills:
        _place_fixture_skill(fixture_skill, tree_dir)
    if prior_conversation is None:
        _commit_initial_state(tree_dir)
    else:
        _commit_state_before(prior_conversation, tree_dir)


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
