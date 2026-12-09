import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from config import DEFAULT_ASSISTANT_SETTINGS, get_user_data_dir, load_assistant_settings


class AppSettingsMigrationTests(unittest.TestCase):
    def test_old_default_model_migrates_to_installed_qwen35(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings_path = root / "assistant_settings.json"
            settings_path.write_text(
                json.dumps(
                    {
                        "ollama_url": "http://localhost:11434",
                        "ollama_model": "qwen2.5:3b",
                    }
                ),
                encoding="utf-8",
            )
            with patch("config.get_base_dir", return_value=root):
                settings = load_assistant_settings()

            saved = json.loads(settings_path.read_text(encoding="utf-8"))

        self.assertEqual(settings["ollama_model"], "qwen3.5:4b")
        self.assertEqual(saved["ollama_model"], "qwen3.5:4b")
        self.assertFalse(settings["launch_at_startup"])

    def test_fresh_settings_default_to_qwen35(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("config.get_base_dir", return_value=Path(directory)):
                self.assertEqual(
                    load_assistant_settings(),
                    DEFAULT_ASSISTANT_SETTINGS,
                )

    def test_legacy_user_data_is_migrated_to_kevin_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            old_dir = Path(directory) / "K-9"
            old_dir.mkdir()
            consent_file = old_dir / "privacy_consent.json"
            consent_file.write_text("accepted", encoding="utf-8")
            with patch.dict("os.environ", {"LOCALAPPDATA": directory}):
                new_dir = get_user_data_dir()
            self.assertEqual(new_dir.name, "Kevin")
            self.assertEqual(
                (new_dir / "privacy_consent.json").read_text(encoding="utf-8"),
                "accepted",
            )
            self.assertFalse(old_dir.exists())


if __name__ == "__main__":
    unittest.main()
