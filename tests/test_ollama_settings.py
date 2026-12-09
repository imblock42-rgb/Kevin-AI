import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from config import load_assistant_settings, validate_ollama_settings
from core.brain import Brain


class OllamaSettingsTests(unittest.TestCase):
    def test_http_is_rejected_for_non_loopback_hosts(self):
        for url in (
            "http://ollama.example:11434",
            "http://192.168.1.20:11434",
        ):
            with self.subTest(url=url):
                with self.assertRaisesRegex(ValueError, "требуется HTTPS"):
                    validate_ollama_settings(url, "qwen2.5:3b")

    def test_http_remains_available_for_loopback_ollama(self):
        for url in (
            "http://localhost:11434",
            "http://127.0.0.1:11434",
            "http://[::1]:11434",
        ):
            with self.subTest(url=url):
                validate_ollama_settings(url, "qwen2.5:3b")

    def test_remote_ollama_can_use_https(self):
        validate_ollama_settings("https://ollama.example:11434", "qwen2.5:3b")

    def test_existing_remote_http_settings_load_so_the_user_can_fix_them(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "assistant_settings.json").write_text(
                json.dumps({"ollama_url": "http://ollama.example:11434"}),
                encoding="utf-8",
            )
            with patch("config.get_base_dir", return_value=root):
                settings = load_assistant_settings()

        self.assertEqual(settings["ollama_url"], "http://ollama.example:11434")

    def test_insecure_remote_http_is_never_sent_to_ollama(self):
        with self.assertLogs(level="ERROR"):
            with patch("core.brain.Brain._ollama_request") as request:
                response = Brain._ask_ollama(
                    "hello",
                    "http://192.168.1.20:11434",
                    "qwen2.5:3b",
                )

        request.assert_not_called()
        self.assertIsNone(response["action"])


if __name__ == "__main__":
    unittest.main()
