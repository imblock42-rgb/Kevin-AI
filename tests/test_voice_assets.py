import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.voice import VoiceManager


class FakeResponse:
    def __init__(self, content):
        self.content = content
        self.offset = 0

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, size):
        chunk = self.content[self.offset : self.offset + size]
        self.offset += len(chunk)
        return chunk


class VoiceAssetTests(unittest.TestCase):
    def setUp(self):
        self.manager = object.__new__(VoiceManager)
        self.statuses = []
        self.manager.on_status = self.statuses.append

    def test_download_verifies_and_installs_asset(self):
        content = b"pinned voice asset"
        digest = hashlib.sha256(content).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "voice.onnx"
            with patch("core.voice.urllib.request.urlopen", return_value=FakeResponse(content)):
                self.manager._download_asset(
                    destination,
                    "revision",
                    "voice.onnx",
                    len(content),
                    digest,
                    "voice.onnx",
                )

            self.assertEqual(destination.read_bytes(), content)
            self.assertTrue(VoiceManager._asset_matches(destination, len(content), digest))
            self.assertFalse(destination.with_name("voice.onnx.download").exists())

    def test_invalid_download_keeps_existing_asset_and_cleans_temporary_file(self):
        content = b"corrupt replacement"
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "voice.onnx"
            destination.write_bytes(b"existing asset")
            with patch("core.voice.urllib.request.urlopen", return_value=FakeResponse(content)):
                with self.assertRaises(ValueError):
                    self.manager._download_asset(
                        destination,
                        "revision",
                        "voice.onnx",
                        len(content),
                        "0" * 64,
                        "voice.onnx",
                    )

            self.assertEqual(destination.read_bytes(), b"existing asset")
            self.assertFalse(destination.with_name("voice.onnx.download").exists())

    def test_english_application_names_are_pronounced_in_russian(self):
        spoken = VoiceManager._prepare_speech_text(
            "Открываю Discord, Telegram, Zoom, YouTube и Qwen3.5:4b."
        )

        self.assertEqual(
            spoken,
            "Открываю Дискорд, Телеграм, Зум, Ютуб и Квэн три точка пять.",
        )


if __name__ == "__main__":
    unittest.main()
