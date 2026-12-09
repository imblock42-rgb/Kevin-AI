import unittest
from unittest.mock import patch

from core.autostart import startup_command


class AutostartTests(unittest.TestCase):
    def test_frozen_startup_uses_app_executable_in_overlay_mode(self):
        with patch("core.autostart.getattr", return_value=True, create=True):
            with patch("core.autostart.sys.executable", r"C:\Kevin\Kevin.exe"):
                command = startup_command()

        self.assertIn("Kevin.exe", command)
        self.assertIn("--minimized", command)

    def test_source_startup_command_includes_script_and_minimized_flag(self):
        with patch("core.autostart.sys.argv", ["main.py"]):
            with patch("core.autostart.sys.executable", r"C:\Python\python.exe"):
                with patch("core.autostart.Path.resolve", return_value=r"C:\K-9\main.py"):
                    command = startup_command()

        self.assertIn("main.py", command)
        self.assertIn("--minimized", command)


if __name__ == "__main__":
    unittest.main()
