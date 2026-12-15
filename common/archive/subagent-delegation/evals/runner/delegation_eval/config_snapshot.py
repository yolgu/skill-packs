"""Freezes the user's real Claude Code configuration for a batch of runs.

Every run starts from the same copy, so runs compare like with like and a run
cannot change the real configuration. The copy keeps what steers the agent
(instructions, settings, skills, agents, commands, rules, hooks) and leaves out
sessions, caches, and credentials.
"""

import hashlib
import json
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

BEHAVIOR_ENTRY_NAMES: tuple[str, ...] = (
    "CLAUDE.md",
    "settings.json",
    "skills",
    "agents",
    "commands",
    "rules",
    "hooks",
    "output-styles",
)
IGNORED_NAMES: frozenset[str] = frozenset({".git", "__pycache__", "node_modules", ".DS_Store", ".venv"})
SETTINGS_FILE_NAME: str = "settings.json"
SKILLS_DIR_NAME: str = "skills"
CONFIG_DIR_PLACEHOLDER: str = "{{CONFIG_DIR}}"
IDENTIFIER_LENGTH: int = 12

# Settings that reach outside a run: plugin loading and servers the run would attach to.
OUTWARD_SETTING_KEYS: frozenset[str] = frozenset(
    {"enabledPlugins", "pluginConfigs", "extraKnownMarketplaces", "enableAllProjectMcpServers", "enabledMcpjsonServers"}
)
NOTIFICATION_SWITCH_KEYS: frozenset[str] = frozenset({"agentPushNotifEnabled"})
NOTIFICATION_HOOK_EVENT: str = "Notification"


@dataclass(frozen=True)
class ConfigSnapshot:
    directory: Path
    identifier: str


def take_config_snapshot(source_config_dir: Path, snapshots_root: Path, evaluated_skill_name: str) -> ConfigSnapshot:
    """Copy the behavior-shaping part of a configuration folder and name it by its content.

    The evaluated skill is left out even if installed: each arm decides whether it is present.
    """
    snapshots_root.mkdir(parents=True, exist_ok=True)
    staging_dir: Path = Path(tempfile.mkdtemp(prefix="staging-", dir=snapshots_root))
    try:
        for entry_name in BEHAVIOR_ENTRY_NAMES:
            source_entry: Path = source_config_dir / entry_name
            if source_entry.exists():
                _copy_resolved(source_entry, staging_dir / entry_name)
        evaluated_skill_dir: Path = staging_dir / SKILLS_DIR_NAME / evaluated_skill_name
        if evaluated_skill_dir.exists():
            shutil.rmtree(evaluated_skill_dir)
        _isolate_settings(staging_dir / SETTINGS_FILE_NAME, source_config_dir)
        identifier: str = content_identifier(staging_dir)
        snapshot_dir: Path = snapshots_root / identifier
        if snapshot_dir.exists():
            shutil.rmtree(staging_dir)
        else:
            staging_dir.rename(snapshot_dir)
    except BaseException:
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise
    return ConfigSnapshot(directory=snapshot_dir, identifier=identifier)


def open_config_snapshot(snapshots_root: Path, identifier: str) -> ConfigSnapshot:
    snapshot_dir: Path = snapshots_root / identifier
    if not snapshot_dir.is_dir():
        raise FileNotFoundError(f"configuration snapshot not found: {snapshot_dir}")
    return ConfigSnapshot(directory=snapshot_dir, identifier=identifier)


def materialize_config(snapshot: ConfigSnapshot, run_config_dir: Path) -> None:
    """Create one run's configuration folder and point the snapshot's own paths at it."""
    shutil.copytree(snapshot.directory, run_config_dir)
    settings_file: Path = run_config_dir / SETTINGS_FILE_NAME
    if settings_file.is_file():
        settings_text: str = settings_file.read_text(encoding="utf-8")
        settings_file.write_text(settings_text.replace(CONFIG_DIR_PLACEHOLDER, str(run_config_dir)), encoding="utf-8")


def _copy_resolved(source: Path, destination: Path) -> None:
    """Copy a file or folder, following symbolic links so the copy stands on its own."""
    resolved: Path = source.resolve()
    if resolved.is_dir():
        destination.mkdir(parents=True, exist_ok=True)
        for child in sorted(resolved.iterdir()):
            if child.name not in IGNORED_NAMES:
                _copy_resolved(child, destination / child.name)
    elif resolved.is_file():
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(resolved, destination)


def _isolate_settings(settings_file: Path, source_config_dir: Path) -> None:
    if not settings_file.is_file():
        return
    settings: object = json.loads(settings_file.read_text(encoding="utf-8"))
    if not isinstance(settings, dict):
        raise ValueError(f"settings file is not a JSON object: {settings_file}")
    isolated_text: str = json.dumps(isolate_settings(settings), ensure_ascii=False, indent=2, sort_keys=True)
    for spelling in _config_dir_spellings(source_config_dir):
        isolated_text = isolated_text.replace(spelling, CONFIG_DIR_PLACEHOLDER)
    settings_file.write_text(isolated_text + "\n", encoding="utf-8")


def isolate_settings(settings: dict[str, object]) -> dict[str, object]:
    """Drop what reaches outside a run and switch off what notifies the user."""
    isolated: dict[str, object] = {key: value for key, value in settings.items() if key not in OUTWARD_SETTING_KEYS}
    for switch_key in NOTIFICATION_SWITCH_KEYS & isolated.keys():
        isolated[switch_key] = False
    hooks: object = isolated.get("hooks")
    if isinstance(hooks, dict):
        isolated["hooks"] = {event: handlers for event, handlers in hooks.items() if event != NOTIFICATION_HOOK_EVENT}
    return isolated


def _config_dir_spellings(source_config_dir: Path) -> list[str]:
    """The ways a settings file may spell the configuration folder's own path."""
    spellings: list[str] = [str(source_config_dir)]
    home: Path = Path.home()
    if source_config_dir.is_relative_to(home):
        relative: str = source_config_dir.relative_to(home).as_posix()
        spellings.extend([f"~/{relative}", f"$HOME/{relative}", f"${{HOME}}/{relative}"])
    return spellings


def content_identifier(directory: Path) -> str:
    """Name a folder by its content: a hash of every file's relative path and bytes, in path order."""
    parts: list[bytes] = []
    for file_path in sorted(path for path in directory.rglob("*") if path.is_file()):
        parts.extend([file_path.relative_to(directory).as_posix().encode("utf-8"), file_path.read_bytes()])
    return hashlib.sha256(b"\0".join(parts)).hexdigest()[:IDENTIFIER_LENGTH]
