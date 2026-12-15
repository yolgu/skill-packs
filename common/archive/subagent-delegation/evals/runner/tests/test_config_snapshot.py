import json
import tempfile
import unittest
from pathlib import Path

from delegation_eval.config_snapshot import (
    CONFIG_DIR_PLACEHOLDER,
    ConfigSnapshot,
    isolate_settings,
    materialize_config,
    open_config_snapshot,
    take_config_snapshot,
)

EVALUATED_SKILL: str = "subagent-delegation"


def build_real_config(root: Path, name: str) -> Path:
    """A configuration folder shaped like a real one: linked skills, private state, settings with its own path."""
    config_dir: Path = root / name
    skill_source: Path = root / f"{name}-skill-sources" / "routing"
    (skill_source / ".git").mkdir(parents=True)
    (skill_source / ".git" / "HEAD").write_text("ref", encoding="utf-8")
    (skill_source / "SKILL.md").write_text("# Routing\n", encoding="utf-8")
    (config_dir / "skills").mkdir(parents=True)
    (config_dir / "skills" / "routing").symlink_to(skill_source, target_is_directory=True)
    (config_dir / "skills" / EVALUATED_SKILL).mkdir()
    (config_dir / "skills" / EVALUATED_SKILL / "SKILL.md").write_text("# Evaluated\n", encoding="utf-8")
    (config_dir / "agents").mkdir()
    (config_dir / "agents" / "reviewer.md").write_text("Review.\n", encoding="utf-8")
    (config_dir / "CLAUDE.md").write_text("Global instructions.\n", encoding="utf-8")
    (config_dir / "projects").mkdir()
    (config_dir / "projects" / "session.jsonl").write_text("{}", encoding="utf-8")
    (config_dir / ".claude.json").write_text('{"oauthAccount": "private"}', encoding="utf-8")
    settings: dict[str, object] = {
        "effortLevel": "high",
        "agentPushNotifEnabled": True,
        "pluginConfigs": {"some-plugin": {}},
        "env": {"CLAUDE_CODE_SUBAGENT_MODEL": "opus"},
        "hooks": {
            "Notification": [{"hooks": [{"type": "command", "command": "say done"}]}],
            "PreToolUse": [{"hooks": [{"type": "command", "command": f"{config_dir}/hooks/check.sh"}]}],
        },
    }
    (config_dir / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    return config_dir


class ConfigSnapshotTest(unittest.TestCase):
    def setUp(self) -> None:
        self._scratch: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
        self.addCleanup(self._scratch.cleanup)
        self.root: Path = Path(self._scratch.name).resolve()
        self.snapshot: ConfigSnapshot = take_config_snapshot(
            build_real_config(self.root, "config-a"), self.root / "snapshots", EVALUATED_SKILL
        )

    def test_keeps_what_steers_the_agent_and_leaves_sessions_and_credentials_behind(self) -> None:
        kept: set[str] = {path.name for path in self.snapshot.directory.iterdir()}

        self.assertEqual(kept, {"CLAUDE.md", "settings.json", "skills", "agents"})

    def test_linked_skills_become_real_files_without_repository_metadata(self) -> None:
        routing_dir: Path = self.snapshot.directory / "skills" / "routing"

        self.assertFalse(routing_dir.is_symlink())
        self.assertEqual((routing_dir / "SKILL.md").read_text(encoding="utf-8"), "# Routing\n")
        self.assertFalse((routing_dir / ".git").exists())

    def test_the_evaluated_skill_is_left_out_for_the_arms_to_add(self) -> None:
        self.assertFalse((self.snapshot.directory / "skills" / EVALUATED_SKILL).exists())

    def test_settings_lose_notifications_and_plugins_but_keep_the_rest(self) -> None:
        settings: dict[str, object] = json.loads((self.snapshot.directory / "settings.json").read_text(encoding="utf-8"))

        self.assertIs(settings["agentPushNotifEnabled"], False)
        self.assertNotIn("pluginConfigs", settings)
        self.assertEqual(settings["env"], {"CLAUDE_CODE_SUBAGENT_MODEL": "opus"})
        self.assertEqual(list(settings["hooks"]), ["PreToolUse"])  # type: ignore[call-overload]

    def test_paths_into_the_real_folder_are_repointed_at_each_run_folder(self) -> None:
        snapshot_settings: str = (self.snapshot.directory / "settings.json").read_text(encoding="utf-8")
        run_config_dir: Path = self.root / "run-1" / "config"
        run_config_dir.parent.mkdir()

        materialize_config(self.snapshot, run_config_dir)

        run_settings: str = (run_config_dir / "settings.json").read_text(encoding="utf-8")
        self.assertIn(f"{CONFIG_DIR_PLACEHOLDER}/hooks/check.sh", snapshot_settings)
        self.assertNotIn(str(self.root / "config-a"), snapshot_settings)
        self.assertIn(f"{run_config_dir}/hooks/check.sh", run_settings)
        self.assertNotIn(CONFIG_DIR_PLACEHOLDER, run_settings)

    def test_the_identifier_depends_on_content_not_on_where_the_folder_is(self) -> None:
        same_content_elsewhere: ConfigSnapshot = take_config_snapshot(
            build_real_config(self.root, "config-b"), self.root / "snapshots", EVALUATED_SKILL
        )
        changed_dir: Path = build_real_config(self.root, "config-c")
        (changed_dir / "CLAUDE.md").write_text("Different instructions.\n", encoding="utf-8")
        changed: ConfigSnapshot = take_config_snapshot(changed_dir, self.root / "snapshots", EVALUATED_SKILL)

        self.assertEqual(len(self.snapshot.identifier), 12)
        self.assertEqual(same_content_elsewhere.identifier, self.snapshot.identifier)
        self.assertNotEqual(changed.identifier, self.snapshot.identifier)

    def test_a_snapshot_can_be_reopened_by_identifier_and_no_staging_folder_is_left(self) -> None:
        reopened: ConfigSnapshot = open_config_snapshot(self.root / "snapshots", self.snapshot.identifier)

        self.assertEqual(reopened, self.snapshot)
        self.assertEqual([path.name for path in (self.root / "snapshots").iterdir()], [self.snapshot.identifier])
        with self.assertRaises(FileNotFoundError):
            open_config_snapshot(self.root / "snapshots", "000000000000")


class IsolateSettingsTest(unittest.TestCase):
    def test_settings_without_outward_parts_are_unchanged(self) -> None:
        settings: dict[str, object] = {"language": "korean", "hooks": {"Stop": []}}

        self.assertEqual(isolate_settings(settings), settings)


if __name__ == "__main__":
    unittest.main()
