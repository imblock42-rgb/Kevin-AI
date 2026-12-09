import hashlib
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from build_release import build_portable_archive, write_checksum_manifest
from kevin_loader import (
    extract_archive_safely,
    install_package,
    parse_checksum_manifest,
)


class ReleaseToolTests(unittest.TestCase):
    def test_checksum_manifest_requires_one_valid_matching_entry(self):
        digest = hashlib.sha256(b"package").hexdigest()
        content = "{}  Kevin-Portable.zip\n{}  Kevin-Downloader.exe\n".format(
            digest,
            "a" * 64,
        ).encode("ascii")
        self.assertEqual(
            parse_checksum_manifest(content, "Kevin-Portable.zip"),
            digest,
        )
        with self.assertRaises(ValueError):
            parse_checksum_manifest(
                (content.decode("ascii") * 2).encode("ascii"),
                "Kevin-Portable.zip",
            )
        with self.assertRaises(ValueError):
            parse_checksum_manifest(b"not-a-checksum\n", "Kevin-Portable.zip")

    def test_safe_extraction_rejects_traversal_and_symlink_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            traversal_archive = root / "traversal.zip"
            with zipfile.ZipFile(traversal_archive, "w") as archive:
                archive.writestr("../outside.txt", "not allowed")
            with self.assertRaises(ValueError):
                extract_archive_safely(traversal_archive, root / "traversal")
            self.assertFalse((root / "outside.txt").exists())

            symlink_archive = root / "symlink.zip"
            symlink = zipfile.ZipInfo("linked-file")
            symlink.create_system = 3
            symlink.external_attr = (stat.S_IFLNK | 0o777) << 16
            with zipfile.ZipFile(symlink_archive, "w") as archive:
                archive.writestr(symlink, "outside.txt")
            with self.assertRaises(ValueError):
                extract_archive_safely(symlink_archive, root / "symlink")

    def test_safe_extraction_writes_normal_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive_path = root / "package.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("Kevin.exe", b"executable")
                archive.writestr("_internal/commands.default.json", b"{}")
            destination = root / "extract"
            extract_archive_safely(archive_path, destination)
            self.assertEqual((destination / "Kevin.exe").read_bytes(), b"executable")
            self.assertEqual(
                (destination / "_internal" / "commands.default.json").read_bytes(),
                b"{}",
            )

    def test_release_package_excludes_user_data_and_voice_weights(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app = root / "app"
            internal = app / "_internal"
            internal.mkdir(parents=True)
            (app / "Kevin.exe").write_bytes(b"app")
            (app / "commands.json").write_text("private", encoding="utf-8")
            (app / "assistant_settings.json").write_text("private", encoding="utf-8")
            (app / ".env").write_text("private", encoding="utf-8")
            (internal / "commands.default.json").write_text("{}", encoding="utf-8")
            (internal / "commands.json").write_text("private", encoding="utf-8")
            (internal / "voice.onnx").write_bytes(b"weights")
            archive_path = root / "Kevin-Portable.zip"

            build_portable_archive(app, archive_path)

            with zipfile.ZipFile(archive_path) as archive:
                names = set(archive.namelist())
            self.assertIn("Kevin.exe", names)
            self.assertIn("_internal/commands.default.json", names)
            self.assertFalse(any(Path(name).name in {
                ".env",
                "assistant_settings.json",
                "commands.json",
                "voice.onnx",
            } for name in names))

    def test_installation_preserves_user_commands_and_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive_path = root / "package.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("Kevin.exe", b"new executable")
                archive.writestr("_internal/commands.default.json", b"{}")
            install_dir = root / "Programs" / "Kevin"
            install_dir.mkdir(parents=True)
            (install_dir / "commands.json").write_text("custom", encoding="utf-8")
            (install_dir / "assistant_settings.json").write_text(
                "settings", encoding="utf-8"
            )
            (install_dir / "Kevin.exe").write_bytes(b"old executable")

            with patch("kevin_loader._ensure_application_closed"):
                executable = install_package(archive_path, install_dir, "v1.0.0")

            self.assertEqual(executable.read_bytes(), b"new executable")
            self.assertEqual(
                (install_dir / "commands.json").read_text(encoding="utf-8"),
                "custom",
            )
            self.assertEqual(
                (install_dir / "assistant_settings.json").read_text(encoding="utf-8"),
                "settings",
            )
            self.assertEqual(
                (install_dir / ".kevin-version").read_text(encoding="utf-8").strip(),
                "v1.0.0",
            )

    def test_checksum_writer_emits_sha256sum_format(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            asset = root / "Kevin-Portable.zip"
            asset.write_bytes(b"package")
            manifest = write_checksum_manifest([asset], root / "SHA256SUMS.txt")
            self.assertEqual(
                parse_checksum_manifest(
                    manifest.read_bytes(),
                    "Kevin-Portable.zip",
                ),
                hashlib.sha256(b"package").hexdigest(),
            )


if __name__ == "__main__":
    unittest.main()
