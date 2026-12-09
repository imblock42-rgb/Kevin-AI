import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import config


class CommandMigrationTests(unittest.TestCase):
    def test_legacy_assistant_name_is_migrated_without_changing_user_commands(self):
        custom_command = {
            "reply": "K-9 готов к работе.",
            "emotion": "neutral",
            "action": None,
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "commands.json"
            path.write_text(
                json.dumps({"моя команда": custom_command}, ensure_ascii=False),
                encoding="utf-8",
            )
            with patch("config.get_base_dir", return_value=Path(directory)):
                config.ensure_commands_file()
            migrated = json.loads(path.read_text(encoding="utf-8"))

        self.assertEqual(migrated["моя команда"]["reply"], "Kevin готов к работе.")
        self.assertIsNone(migrated["моя команда"]["action"])

    def test_legacy_discord_web_macro_migrates_to_app_and_keeps_web_alias(self):
        legacy = {
            "reply": "Открываю Discord, сэр.",
            "emotion": "focused",
            "action": {
                "type": "open_url",
                "url": "https://discord.com/app",
            },
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "commands.json"
            path.write_text(
                json.dumps({"открой discord": legacy}, ensure_ascii=False),
                encoding="utf-8",
            )
            with patch("config.get_base_dir", return_value=Path(directory)):
                config.ensure_commands_file()
            migrated = json.loads(path.read_text(encoding="utf-8"))

        self.assertEqual(
            migrated["открой discord"]["action"],
            {"type": "open_app", "name": "Discord"},
        )
        self.assertEqual(
            migrated["открой сайт discord"]["action"],
            {"type": "open_url", "url": "https://discord.com/app"},
        )

    def test_war_thunder_legacy_macros_migrate_to_direct_launch(self):
        legacy_game = {
            "reply": "Запускаю War Thunder через Steam, сэр.",
            "emotion": "focused",
            "action": {
                "type": "launch_app",
                "target": "steam://rungameid/236390",
                "args": [],
            },
        }
        legacy_site = {
            "reply": "Открываю страницу игры.",
            "emotion": "focused",
            "action": {"type": "open_url", "url": "https://warthunder.com"},
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "commands.json"
            path.write_text(
                json.dumps(
                    {
                        "открой вар тандер": legacy_game,
                        "открой war thunder": legacy_site,
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            with patch("config.get_base_dir", return_value=Path(directory)):
                config.ensure_commands_file()
            migrated = json.loads(path.read_text(encoding="utf-8"))

        self.assertEqual(
            migrated["открой вар тандер"]["action"]["target"],
            "war_thunder",
        )
        self.assertEqual(
            migrated["открой war thunder"]["action"]["target"],
            "war_thunder",
        )
        self.assertEqual(
            migrated["открой сайт war thunder"]["reply"],
            "Открываю страницу игры.",
        )


if __name__ == "__main__":
    unittest.main()
