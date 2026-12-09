import os
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from core.executor import ActionCancelled, ActionExecutor


class ExecutorActionTests(unittest.TestCase):
    @staticmethod
    def _approve(request):
        request.accepted = True
        request.event.set()

    @staticmethod
    def _decline(request):
        request.event.set()

    def test_search_files_scans_mounted_local_volumes_by_filename(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            expected = root / "monthly-report.txt"
            expected.write_text("private contents", encoding="utf-8")
            with patch(
                "core.executor.psutil.disk_partitions",
                return_value=[SimpleNamespace(mountpoint=directory, opts="rw,fixed")],
            ):
                result = ActionExecutor._search_files(
                    {"query": "monthly report"}
                )

        self.assertIn(str(expected), result)
        self.assertNotIn("private contents", result)

    def test_read_text_file_reads_only_supported_small_text_files(self):
        with tempfile.TemporaryDirectory() as directory:
            text_file = Path(directory) / "notes.txt"
            text_file.write_text("local notes", encoding="utf-8")
            result = ActionExecutor._read_text_file({"path": str(text_file)})
            self.assertIn("local notes", result)

            executable = Path(directory) / "program.exe"
            executable.write_bytes(b"not text")
            with self.assertRaises(ValueError):
                ActionExecutor._read_text_file({"path": str(executable)})

    def test_open_path_opens_documents_but_not_executables(self):
        with tempfile.TemporaryDirectory() as directory:
            document = Path(directory) / "notes.docx"
            document.write_bytes(b"document")
            executable = Path(directory) / "program.exe"
            executable.write_bytes(b"program")
            with patch("core.executor.platform.system", return_value="Windows"):
                with patch("core.executor.os.startfile", create=True) as startfile:
                    result = ActionExecutor._open_path({"path": str(document)})
                    with self.assertRaises(ValueError):
                        ActionExecutor._open_path({"path": str(executable)})

        resolved_document = str(document.resolve())
        startfile.assert_called_once_with(resolved_document)
        self.assertIn(resolved_document, result)

    def test_create_directory_is_not_changed_when_confirmation_is_declined(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "new-folder"
            executor = ActionExecutor(confirmation_handler=self._decline)
            with self.assertRaises(ActionCancelled):
                executor.execute(
                    {"type": "create_directory", "path": str(target)}
                )
            self.assertFalse(target.exists())

    def test_untrusted_file_disclosure_action_requires_confirmation(self):
        action = {"type": "read_text_file", "path": r"C:\notes.txt"}
        executor = ActionExecutor(confirmation_handler=self._decline)

        with self.assertRaises(ActionCancelled):
            executor.confirm_untrusted_action(action)

    def test_create_directory_requires_and_obeys_explicit_confirmation(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "new-folder"
            executor = ActionExecutor(confirmation_handler=self._approve)
            result = executor.execute(
                {"type": "create_directory", "path": str(target)}
            )
            self.assertTrue(target.is_dir())
            self.assertIn(str(target.resolve()), result)

    def test_file_move_never_overwrites_an_existing_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.txt"
            destination = Path(directory) / "destination.txt"
            source.write_text("source", encoding="utf-8")
            destination.write_text("keep", encoding="utf-8")
            executor = ActionExecutor(confirmation_handler=self._approve)
            with self.assertRaises(FileExistsError):
                executor.execute(
                    {
                        "type": "move_file",
                        "source": str(source),
                        "destination": str(destination),
                    }
                )
            self.assertEqual(source.read_text(encoding="utf-8"), "source")
            self.assertEqual(destination.read_text(encoding="utf-8"), "keep")

    def test_file_mutations_reject_symlink_paths_before_confirmation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target.txt"
            target.write_text("keep", encoding="utf-8")
            source_link = root / "source-link.txt"
            delete_link = root / "delete-link.txt"
            confirmation_handler = Mock()
            executor = ActionExecutor(confirmation_handler=confirmation_handler)
            real_lstat = Path.lstat

            def lstat_with_links(path):
                if path in (source_link, delete_link):
                    return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
                return real_lstat(path)

            with patch.object(Path, "lstat", lstat_with_links):
                with self.assertRaises(ValueError):
                    executor.execute(
                        {
                            "type": "move_file",
                            "source": str(source_link),
                            "destination": str(root / "moved.txt"),
                        }
                    )
                with self.assertRaises(ValueError):
                    executor.execute(
                        {"type": "delete_file", "path": str(delete_link)}
                    )

            confirmation_handler.assert_not_called()
            self.assertEqual(target.read_text(encoding="utf-8"), "keep")
            self.assertFalse((root / "moved.txt").exists())

    def test_file_move_to_existing_folder_keeps_filename_and_requires_confirmation(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.txt"
            destination_folder = Path(directory) / "archive"
            source.write_text("source", encoding="utf-8")
            destination_folder.mkdir()
            executor = ActionExecutor(confirmation_handler=self._approve)
            result = executor.execute(
                {
                    "type": "move_file",
                    "source": str(source),
                    "destination": str(destination_folder),
                }
            )
            moved = destination_folder / source.name
            self.assertTrue(moved.is_file())
            self.assertFalse(source.exists())
            self.assertIn(str(moved.resolve()), result)

    def test_file_delete_uses_recycle_bin_after_confirmation(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "remove-me.txt"
            target.write_text("test", encoding="utf-8")
            confirmation_actions = []

            def approve_and_capture(request):
                confirmation_actions.append(request.action)
                self._approve(request)

            with patch("core.executor.platform.system", return_value="Windows"):
                with patch(
                    "win32com.shell.shell.SHFileOperation",
                    return_value=(0, False),
                ) as shell_operation:
                    result = ActionExecutor(
                        confirmation_handler=approve_and_capture
                    ).execute(
                        {
                            "type": "delete_file",
                            "path": str(target.parent / "temporary" / ".." / target.name),
                        }
                    )

        flags = shell_operation.call_args.args[0][4]
        from win32com.shell import shellcon

        self.assertTrue(flags & shellcon.FOF_ALLOWUNDO)
        self.assertIn("корзину", result)
        self.assertEqual(confirmation_actions[0]["path"], str(target.resolve()))

    def test_war_thunder_is_found_and_launched_as_a_local_executable(self):
        with tempfile.TemporaryDirectory() as directory:
            install_dir = Path(directory) / "Games" / "War Thunder"
            install_dir.mkdir(parents=True)
            launcher = install_dir / "launcher.exe"
            launcher.write_bytes(b"test")
            with patch("core.executor.platform.system", return_value="Windows"):
                with patch(
                    "core.executor.psutil.disk_partitions",
                    return_value=[
                        SimpleNamespace(mountpoint=directory, opts="rw,fixed")
                    ],
                ):
                    with patch.dict(
                        os.environ,
                        {"PROGRAMFILES": directory, "LOCALAPPDATA": directory},
                        clear=False,
                    ):
                        with patch("core.executor.subprocess.Popen") as popen:
                            result = ActionExecutor().execute(
                                {"type": "launch_app", "target": "war_thunder"}
                            )

        popen.assert_called_once_with(
            [str(launcher)], cwd=str(install_dir), shell=False
        )
        self.assertIn("напрямую", result)
        self.assertNotIn("Steam-команда", result)

    def test_open_app_maps_calculator_name_to_installed_windows_executable(self):
        executable = r"C:\Windows\System32\calc.exe"
        with patch("core.executor.platform.system", return_value="Windows"):
            with patch("core.executor.shutil.which", return_value=None):
                with patch.object(
                    ActionExecutor,
                    "_resolve_known_windows_app",
                    return_value=executable,
                ):
                    with patch("core.executor.subprocess.Popen") as popen:
                        ActionExecutor().execute(
                            {"type": "open_app", "name": "Калькулятор"}
                        )

        popen.assert_called_once_with([executable], shell=False)

    def test_open_app_maps_zoom_alias_to_installed_application(self):
        executable = r"C:\Users\user\AppData\Roaming\Zoom\bin\Zoom.exe"
        with patch("core.executor.platform.system", return_value="Windows"):
            with patch("core.executor.shutil.which", return_value=None):
                with patch.object(
                    ActionExecutor,
                    "_resolve_known_windows_app",
                    return_value=executable,
                ) as resolve:
                    with patch("core.executor.subprocess.Popen") as popen:
                        ActionExecutor().execute(
                            {"type": "open_app", "name": "Зум"}
                        )

        resolve.assert_called_once_with("zoom")
        popen.assert_called_once_with([executable], shell=False)


if __name__ == "__main__":
    unittest.main()
