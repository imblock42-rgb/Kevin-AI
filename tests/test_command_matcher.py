import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from core.brain import Brain
from core.command_matcher import match_command
from core.default_commands import DEFAULT_COMMANDS


YOUTUBE_COMMAND = {
    "открой ютуб": {
        "reply": "Открываю YouTube, сэр.",
        "emotion": "focused",
        "action": {"type": "open_url", "url": "https://www.youtube.com"},
    }
}


class CommandMatcherTests(unittest.TestCase):
    def test_matches_english_name_and_common_speech_recognition_typo(self):
        for phrase in (
            "открой Youtube",
            "открой ютут",
            "откруй ютуб",
            "пожалуйста запусти ютуб",
        ):
            with self.subTest(phrase=phrase):
                matched = match_command(phrase, YOUTUBE_COMMAND)
                self.assertIsNotNone(matched)
                self.assertEqual(matched[0], "открой ютуб")

    def test_variants_select_youtube_from_the_full_default_catalog(self):
        for phrase in (
            "открой ютут",
            "открой Youtube",
            "ютуб открой",
            "запусти YouTube",
        ):
            with self.subTest(phrase=phrase):
                matched = match_command(phrase, DEFAULT_COMMANDS)
                self.assertIsNotNone(matched)
                self.assertEqual(
                    matched[1]["action"],
                    {"type": "open_url", "url": "https://www.youtube.com"},
                )

    def test_opening_discord_launches_app_and_website_has_explicit_phrase(self):
        application = match_command("открой дискорд", DEFAULT_COMMANDS)

        self.assertEqual(
            application[1]["action"],
            {"type": "open_app", "name": "Discord"},
        )
        launched = match_command("запусти дискорд", DEFAULT_COMMANDS)
        self.assertEqual(launched[1]["action"], application[1]["action"])
        website = match_command("открой сайт discord", DEFAULT_COMMANDS)
        self.assertEqual(website[1]["action"], {
            "type": "open_url",
            "url": "https://discord.com/app",
        })

    def test_telegram_and_zoom_phrases_open_installed_apps(self):
        for phrase, app in (
            ("открой телеграм", "Telegram"),
            ("запусти telegram", "Telegram"),
            ("открой зум", "Zoom"),
            ("запусти zoom", "Zoom"),
        ):
            with self.subTest(phrase=phrase):
                matched = match_command(phrase, DEFAULT_COMMANDS)
                self.assertIsNotNone(matched)
                self.assertEqual(
                    matched[1]["action"],
                    {"type": "open_app", "name": app},
                )

    def test_war_thunder_default_commands_target_the_local_game(self):
        for phrase in ("открой вар тандер", "открой war thunder", "запусти вар тандер"):
            with self.subTest(phrase=phrase):
                matched = match_command(phrase, DEFAULT_COMMANDS)
                self.assertIsNotNone(matched)
                self.assertEqual(
                    matched[1]["action"],
                    {"type": "launch_app", "target": "war_thunder", "args": []},
                )
        website = match_command("открой сайт war thunder", DEFAULT_COMMANDS)
        self.assertEqual(
            website[1]["action"],
            {"type": "open_url", "url": "https://warthunder.com"},
        )

    def test_rejects_unrelated_or_ambiguous_phrases(self):
        self.assertIsNone(match_command("что такое YouTube", YOUTUBE_COMMAND))
        self.assertIsNone(match_command("открой YouTube и Discord", YOUTUBE_COMMAND))

    def test_brain_executes_fuzzy_match_as_local_command_without_ollama(self):
        with tempfile.TemporaryDirectory() as directory:
            command_path = Path(directory) / "commands.json"
            command_path.write_text(json.dumps(YOUTUBE_COMMAND), encoding="utf-8")
            brain = object.__new__(Brain)
            brain.commands_path = command_path
            brain._commands_lock = threading.Lock()
            with patch("core.brain.load_commands", return_value=YOUTUBE_COMMAND):
                with patch.object(Brain, "get_ollama_settings", side_effect=AssertionError):
                    response = brain.respond("открой ютут")

        self.assertEqual(response["source"], "local")
        self.assertEqual(response["action"], YOUTUBE_COMMAND["открой ютуб"]["action"])


if __name__ == "__main__":
    unittest.main()
