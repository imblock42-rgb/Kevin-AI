import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.bootstrap import (
    INSTALLER_NAME,
    OLLAMA_INSTALLER_URL,
    download_ollama_installer,
    launch_ollama_installer,
    verify_ollama_installer,
)


class InstallerResponse:
    def __init__(self, content, url=OLLAMA_INSTALLER_URL):
        self.content = content
        self.offset = 0
        self.headers = {"Content-Length": str(len(content))}
        self.url = url

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def geturl(self):
        return self.url

    def read(self, size):
        chunk = self.content[self.offset : self.offset + size]
        self.offset += len(chunk)
        return chunk


class BootstrapSecurityTests(unittest.TestCase):
    def test_unverified_download_is_never_installed(self):
        content = b"unsigned installer"
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"LOCALAPPDATA": directory}):
                with patch(
                    "core.bootstrap.urllib.request.urlopen",
                    return_value=InstallerResponse(content),
                ):
                    with patch(
                        "core.bootstrap.verify_ollama_installer",
                        side_effect=RuntimeError("invalid signature"),
                    ):
                        with self.assertRaisesRegex(RuntimeError, "invalid signature"):
                            download_ollama_installer(lambda *_args: None)

            download_dir = Path(directory) / "Kevin" / "downloads"
            self.assertFalse((download_dir / INSTALLER_NAME).exists())
            self.assertEqual(list(download_dir.iterdir()), [])

    def test_verified_download_is_installed_atomically(self):
        content = b"signed installer"
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"LOCALAPPDATA": directory}):
                with patch(
                    "core.bootstrap.urllib.request.urlopen",
                    return_value=InstallerResponse(content),
                ):
                    with patch(
                        "core.bootstrap.verify_ollama_installer"
                    ) as verify:
                        destination = download_ollama_installer(lambda *_args: None)

            self.assertEqual(destination.name, INSTALLER_NAME)
            self.assertEqual(destination.read_bytes(), content)
            verify.assert_called_once()
            self.assertEqual(list(destination.parent.iterdir()), [destination])

    def test_https_downgrade_redirect_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"LOCALAPPDATA": directory}):
                with patch(
                    "core.bootstrap.urllib.request.urlopen",
                    return_value=InstallerResponse(b"installer", "http://ollama.example/file"),
                ):
                    with self.assertRaisesRegex(RuntimeError, "по HTTPS"):
                        download_ollama_installer(lambda *_args: None)

            download_dir = Path(directory) / "Kevin" / "downloads"
            self.assertEqual(list(download_dir.iterdir()), [])

    def test_installer_is_verified_again_before_launch(self):
        with tempfile.TemporaryDirectory() as directory:
            installer = Path(directory) / INSTALLER_NAME
            installer.write_bytes(b"installer")
            with patch(
                "core.bootstrap.verify_ollama_installer",
                side_effect=RuntimeError("invalid signature"),
            ):
                with patch("core.bootstrap.subprocess.Popen") as popen:
                    with self.assertRaisesRegex(RuntimeError, "invalid signature"):
                        launch_ollama_installer(installer)

        popen.assert_not_called()

    def test_authenticode_verification_requires_valid_ollama_publisher(self):
        if os.name != "nt":
            self.skipTest("Windows Authenticode is only available on Windows.")

        with tempfile.TemporaryDirectory() as directory:
            installer = Path(directory) / INSTALLER_NAME
            installer.write_bytes(b"installer")
            with patch(
                "core.bootstrap.subprocess.run",
                return_value=type(
                    "Result", (), {"returncode": 0, "stdout": "verified\n"}
                )(),
            ) as run:
                verify_ollama_installer(installer)

        command = run.call_args.args[0]
        self.assertIn("Get-AuthenticodeSignature", command[-1])
        self.assertIn("Ollama", command[-1])
        self.assertFalse(run.call_args.kwargs["shell"])


if __name__ == "__main__":
    unittest.main()
