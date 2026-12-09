import os
import platform
import re
import shutil
import stat
import subprocess
import threading
import webbrowser
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

import psutil


SAFE_HOTKEYS = {
    ("alt", "tab"),
    ("win", "d"),
    ("win", "e"),
    ("ctrl", "c"),
    ("ctrl", "v"),
    ("ctrl", "a"),
    ("ctrl", "z"),
    ("ctrl", "s"),
    ("win", "shift", "s"),
    ("ctrl", "shift", "esc"),
}
TEXT_FILE_EXTENSIONS = {
    ".cfg", ".csv", ".ini", ".json", ".log", ".md", ".py", ".sql", ".toml",
    ".txt", ".xml", ".yaml", ".yml",
}
APP_NAME_ALIASES = {
    "блокнот": "notepad.exe",
    "notepad": "notepad.exe",
    "калькулятор": "calc.exe",
    "calculator": "calc.exe",
    "проводник": "explorer.exe",
    "explorer": "explorer.exe",
    "paint": "mspaint.exe",
    "задачи": "taskmgr.exe",
    "диспетчерзадач": "taskmgr.exe",
    "taskmanager": "taskmgr.exe",
    "discord": "discord",
    "дискорд": "discord",
    "telegram": "telegram",
    "телеграм": "telegram",
    "телеграмм": "telegram",
    "steam": "steam",
    "стим": "steam",
    "spotify": "spotify",
    "спотифай": "spotify",
    "chrome": "chrome",
    "googlechrome": "chrome",
    "edge": "msedge",
    "microsoftedge": "msedge",
    "зум": "zoom",
    "zoom": "zoom",
    "microsoftteams": "teams",
    "teams": "teams",
    "тимс": "teams",
    "visualstudiocode": "code",
    "vscode": "code",
}
OPENABLE_FILE_EXTENSIONS = TEXT_FILE_EXTENSIONS | {
    ".avi", ".bmp", ".doc", ".docx", ".flac", ".gif", ".jpeg", ".jpg",
    ".mkv", ".mov", ".mp3", ".mp4", ".ods", ".odt", ".ogg", ".pdf",
    ".png", ".ppt", ".pptx", ".rtf", ".wav", ".webp", ".xls", ".xlsx",
}
NON_OPENABLE_SCRIPT_EXTENSIONS = {
    ".bat", ".cmd", ".com", ".exe", ".lnk", ".msi", ".ps1", ".py", ".reg",
    ".scr", ".url", ".vbs",
}
PROTECTED_DIRECTORY_NAMES = {
    "windows", "program files", "program files (x86)", "programdata",
    "$recycle.bin", "system volume information",
}


class ActionCancelled(RuntimeError):
    """Raised when the user declines a requested file-system change."""


@dataclass
class ConfirmationRequest:
    action: dict
    event: threading.Event = field(default_factory=threading.Event)
    accepted: bool = False


class ActionExecutor:
    UNTRUSTED_ACTION_TYPES = {
        "open_app",
        "open_url",
        "search_files",
        "read_text_file",
        "open_path",
    }

    def __init__(self, voice=None, confirmation_handler=None):
        self.voice = voice
        self.confirmation_handler = confirmation_handler

    def execute(self, action):
        if not isinstance(action, dict):
            raise ValueError("Действие должно быть объектом.")
        action_type = action.get("type")
        handlers = {
            "launch_app": self._launch_app,
            "open_app": self._open_app,
            "open_url": self._open_url,
            "search_files": self._search_files,
            "read_text_file": self._read_text_file,
            "open_path": self._open_path,
            "create_directory": self._create_directory,
            "move_file": self._move_file,
            "delete_file": self._delete_file,
            "hotkey": self._hotkey,
            "sequence": self._sequence,
            "telemetry": self._telemetry,
            "mute_voice": self._mute_voice,
        }
        handler = handlers.get(action_type)
        if handler is None:
            raise ValueError("Неизвестный тип действия: {!r}".format(action_type))
        return handler(action)

    def confirm_untrusted_action(self, action):
        if action.get("type") in self.UNTRUSTED_ACTION_TYPES:
            self._request_confirmation(action)

    @staticmethod
    def _launch_app(action):
        target = action.get("target")
        args = action.get("args", [])
        if not isinstance(target, str) or not target.strip():
            raise ValueError("Для запуска приложения нужен target.")
        if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
            raise ValueError("Аргументы запуска должны быть списком строк.")
        target = target.strip()

        if target.casefold() in {
            "war_thunder",
            "steam://rungameid/236390",
        }:
            executable = ActionExecutor._resolve_warthunder()
            if executable is None:
                raise FileNotFoundError(
                    "Не найден запускатель War Thunder. Проверьте установку игры."
                )
            subprocess.Popen([str(executable)], cwd=str(executable.parent), shell=False)
            return "War Thunder запущен напрямую: {}".format(executable)

        if target.startswith("steam://"):
            if platform.system() == "Windows":
                os.startfile(target)
            else:
                webbrowser.open(target)
            return "Steam-команда отправлена."

        executable = shutil.which(target)
        normalized_target = target.casefold()
        if normalized_target.endswith(".exe"):
            normalized_target = normalized_target[:-4]
        if executable is None and platform.system() == "Windows":
            executable = ActionExecutor._resolve_known_windows_app(normalized_target)
        if executable is None and platform.system() == "Windows":
            protocol = {"discord": "discord://", "telegram": "tg://"}.get(normalized_target)
            if protocol:
                try:
                    os.startfile(protocol)
                except OSError as error:
                    raise FileNotFoundError(
                        "{} не найден. Установите приложение и повторите команду.".format(target)
                    ) from error
                return "Запущено: {}".format(target)
        if executable is None:
            raise FileNotFoundError(
                "Приложение не найдено. Проверьте установку или укажите полный путь: {}".format(target)
            )
        subprocess.Popen([executable] + args, shell=False)
        return "Запущено: {}".format(target)

    def _open_app(self, action):
        name = action.get("name")
        if not isinstance(name, str) or not name.strip() or len(name) > 100:
            raise ValueError("Для запуска приложения укажите его название.")
        name = name.strip()
        normalized = ActionExecutor._normalize_app_name(name)
        if normalized in {"warthunder", "warthunderlauncher"}:
            return self._launch_app(
                {"target": "war_thunder", "args": []}
            )
        normalized = APP_NAME_ALIASES.get(normalized, normalized)

        executable = shutil.which(normalized)
        if executable is None and platform.system() == "Windows":
            executable = self._resolve_known_windows_app(normalized)
        if executable:
            subprocess.Popen([executable], shell=False)
            return "Запущено приложение {}.".format(name)

        shortcut = self._resolve_start_menu_shortcut(name)
        if shortcut is None:
            raise FileNotFoundError(
                "Не удалось однозначно определить установленное приложение «{}».".format(name)
            )
        if platform.system() != "Windows":
            raise OSError("Запуск ярлыков меню доступен только в Windows.")
        os.startfile(str(shortcut))
        return "Запущено приложение {}.".format(shortcut.stem)

    @staticmethod
    def _normalize_app_name(name):
        return re.sub(r"[^a-zа-я0-9]+", "", name.casefold().replace("ё", "е"))

    @staticmethod
    def _resolve_start_menu_shortcut(name):
        roots = (
            Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
            if os.environ.get("APPDATA")
            else None,
            Path(os.environ["PROGRAMDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
            if os.environ.get("PROGRAMDATA")
            else None,
        )
        requested = ActionExecutor._normalize_app_name(name)
        candidates = []
        for root in roots:
            if root is None or not root.is_dir():
                continue
            try:
                candidates.extend(path for path in root.rglob("*.lnk") if path.is_file())
            except OSError:
                continue
        exact = [
            path for path in candidates
            if ActionExecutor._normalize_app_name(path.stem) == requested
        ]
        if len(exact) == 1:
            return exact[0]
        if len(exact) > 1:
            return None

        ranked = sorted(
            [
                (
                    SequenceMatcher(
                        None,
                        requested,
                        ActionExecutor._normalize_app_name(path.stem),
                        autojunk=False,
                    ).ratio(),
                    path,
                )
                for path in candidates
            ],
            key=lambda match: match[0],
            reverse=True,
        )
        if not ranked or ranked[0][0] < 0.88:
            return None
        if len(ranked) > 1 and ranked[0][0] - ranked[1][0] < 0.1:
            return None
        return ranked[0][1]

    @staticmethod
    def _resolve_warthunder():
        if platform.system() != "Windows":
            return None
        roots = []
        for variable in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            value = os.environ.get(variable)
            if value:
                roots.append(Path(value))

        install_dirs = []
        seen_install_dirs = set()

        def add_install_dir(path):
            key = str(path).casefold()
            if key not in seen_install_dirs:
                seen_install_dirs.add(key)
                install_dirs.append(path)

        for root in roots:
            for path in (
                root / "Steam" / "steamapps" / "common" / "War Thunder",
                root / "SteamLibrary" / "steamapps" / "common" / "War Thunder",
                root / "Games" / "War Thunder",
                root / "Games" / "WarThunder",
                root / "War Thunder",
                root / "WarThunder",
            ):
                add_install_dir(path)

        for partition in psutil.disk_partitions(all=False):
            if "cdrom" in (partition.opts or "").casefold():
                continue
            drive = Path(partition.mountpoint)
            for path in (
                drive / "Steam" / "steamapps" / "common" / "War Thunder",
                drive / "SteamLibrary" / "steamapps" / "common" / "War Thunder",
                drive / "steamapps" / "common" / "War Thunder",
                drive / "Games" / "War Thunder",
                drive / "Games" / "WarThunder",
                drive / "War Thunder",
                drive / "WarThunder",
            ):
                add_install_dir(path)

        steam_roots = set()
        for variable in ("PROGRAMFILES", "PROGRAMFILES(X86)"):
            value = os.environ.get(variable)
            if value:
                steam_roots.add(Path(value) / "Steam")
        local = os.environ.get("LOCALAPPDATA")
        if local:
            steam_roots.add(Path(local) / "Programs" / "Steam")
        for steam_root in steam_roots:
            add_install_dir(steam_root / "steamapps" / "common" / "War Thunder")
            library_file = steam_root / "steamapps" / "libraryfolders.vdf"
            if not library_file.is_file():
                continue
            try:
                library_text = library_file.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for library_path in re.findall(r'"path"\s+"((?:[^"\\]|\\.)+)"', library_text):
                library_path = library_path.replace("\\\\", "\\")
                add_install_dir(
                    Path(library_path) / "steamapps" / "common" / "War Thunder"
                )

        for executable_name in (
            "launcher.exe",
            "win64/launcher.exe",
            "aces.exe",
            "win64/aces.exe",
        ):
            for install_dir in install_dirs:
                executable = install_dir / executable_name
                if executable.is_file():
                    return executable
        return None

    def _request_confirmation(self, action):
        if self.confirmation_handler is None:
            raise ActionCancelled("Подтверждение операции недоступно.")
        request = ConfirmationRequest(action)
        self.confirmation_handler(request)
        if not request.event.wait(timeout=120):
            raise ActionCancelled("Время ожидания подтверждения истекло.")
        if not request.accepted:
            raise ActionCancelled("Операция отменена пользователем.")

    @staticmethod
    def _absolute_path(value, field_name="path", reject_reparse_points=False):
        if not isinstance(value, str) or not value.strip() or len(value) > 2048:
            raise ValueError("Укажите допустимый полный путь для поля {}.".format(field_name))
        raw_path = value.strip().strip("\"'")
        if raw_path.startswith(("\\\\", "//")):
            raise ValueError("Пути к сетевым ресурсам не разрешены.")
        path = Path(raw_path).expanduser()
        if not path.is_absolute():
            raise ValueError("Путь должен быть полным.")
        path = Path(os.path.abspath(str(path)))
        if reject_reparse_points:
            ActionExecutor._reject_reparse_points(path, field_name)
        try:
            return path.resolve(strict=False)
        except OSError as error:
            raise ValueError("Не удалось проверить путь: {}".format(error)) from error

    @staticmethod
    def _reject_reparse_points(path, field_name):
        reparse_tags = {0xA0000003, 0xA000000C}
        for candidate in reversed((path,) + tuple(path.parents)):
            try:
                details = candidate.lstat()
            except FileNotFoundError:
                continue
            except OSError as error:
                raise ValueError(
                    "Не удалось проверить путь для поля {}: {}".format(field_name, error)
                ) from error
            is_junction = getattr(candidate, "is_junction", None)
            if (
                stat.S_ISLNK(details.st_mode)
                or getattr(details, "st_reparse_tag", None) in reparse_tags
                or (is_junction is not None and is_junction())
            ):
                raise ValueError(
                    "Пути через символьные ссылки и точки подключения запрещены "
                    "для поля {}.".format(field_name)
                )

    @staticmethod
    def _ensure_unprotected_path(path):
        if path.parent == path:
            raise ValueError("Действия с корнем диска запрещены.")
        protected = []
        for variable in ("WINDIR", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA"):
            root = os.environ.get(variable)
            if root:
                protected.append(Path(root).resolve(strict=False))
        protected.append(Path(path.anchor).resolve(strict=False) / "$RECYCLE.BIN")
        for root in protected:
            try:
                path.relative_to(root)
            except ValueError:
                continue
            raise ValueError("Изменения в системных папках запрещены.")
        if any(part.casefold() in PROTECTED_DIRECTORY_NAMES for part in path.parts):
            raise ValueError("Изменения в системных папках запрещены.")

    @staticmethod
    def _search_files(action):
        query = action.get("query")
        if not isinstance(query, str) or len(query.strip()) < 2 or len(query) > 100:
            raise ValueError("Для поиска укажите не менее двух символов имени файла.")
        terms = [term.casefold() for term in re.findall(r"[a-zа-я0-9._-]+", query)]
        if not terms:
            raise ValueError("В запросе не найдено допустимых символов.")
        partitions = [
            partition for partition in psutil.disk_partitions(all=False)
            if "cdrom" not in (partition.opts or "").casefold()
        ]
        matches = []
        scan_errors = []
        scanned_roots = 0

        def on_error(error):
            scan_errors.append(str(error))

        for partition in partitions:
            root = Path(partition.mountpoint)
            if not root.is_dir():
                continue
            scanned_roots += 1
            for current, directories, filenames in os.walk(
                str(root), onerror=on_error, followlinks=False
            ):
                directories[:] = [
                    name for name in directories
                    if name.casefold() not in PROTECTED_DIRECTORY_NAMES
                ]
                for filename in filenames:
                    normalized = filename.casefold()
                    if all(term in normalized for term in terms):
                        matches.append(str(Path(current) / filename))
                        if len(matches) >= 20:
                            break
                if len(matches) >= 20:
                    break
            if len(matches) >= 20:
                break

        if matches:
            result = "Совпадений в показанной выдаче: {}:\n{}".format(
                len(matches),
                "\n".join(matches),
            )
        else:
            result = "Файлы по запросу «{}» не найдены.".format(query.strip())
        if len(matches) >= 20:
            result += "\nДостигнут лимит выдачи — 20 совпадений."
        result += "\nПроверено подключённых дисков: {}.".format(scanned_roots)
        if scan_errors:
            result += "\nНе удалось прочитать некоторые папки: {}.".format(
                len(scan_errors)
            )
        return result

    @staticmethod
    def _read_text_file(action):
        path = ActionExecutor._absolute_path(action.get("path"))
        if not path.is_file() or path.suffix.casefold() not in TEXT_FILE_EXTENSIONS:
            raise ValueError("Чтение разрешено только для обычных текстовых файлов.")
        if path.stat().st_size > 1024 * 1024:
            raise ValueError("Файл больше 1 МБ. Укажите меньший текстовый файл.")
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError as error:
            raise OSError("Не удалось прочитать файл: {}".format(error)) from error
        if len(content) > 20000:
            content = content[:20000] + "\n[Текст обрезан до 20 000 символов.]"
        return "Содержимое файла {}:\n{}".format(path, content)

    @staticmethod
    def _open_path(action):
        path = ActionExecutor._absolute_path(action.get("path"), "path")
        if not path.exists():
            raise FileNotFoundError("Путь не найден: {}".format(path))
        if path.is_file() and (
            path.suffix.casefold() not in OPENABLE_FILE_EXTENSIONS
            or path.suffix.casefold() in NON_OPENABLE_SCRIPT_EXTENSIONS
        ):
            raise ValueError("Этот тип файла не открывается как документ.")
        if platform.system() != "Windows":
            raise OSError("Открытие файлов через системное приложение доступно в Windows.")
        os.startfile(str(path))
        return "Открываю {}.".format(path)

    def _create_directory(self, action):
        path = self._absolute_path(action.get("path"))
        if path.exists():
            raise FileExistsError("Путь уже существует: {}".format(path))
        ActionExecutor._ensure_unprotected_path(path)
        self._request_confirmation(action)
        path.mkdir(parents=True, exist_ok=False)
        return "Папка создана: {}".format(path)

    def _move_file(self, action):
        source = self._absolute_path(
            action.get("source"), "source", reject_reparse_points=True
        )
        destination = self._absolute_path(
            action.get("destination"), "destination", reject_reparse_points=True
        )
        if not source.is_file() or source.is_symlink():
            raise ValueError("Перемещение разрешено только для обычного файла.")
        if destination.is_dir():
            destination = destination / source.name
        if destination.exists():
            raise FileExistsError("Файл назначения уже существует: {}".format(destination))
        ActionExecutor._ensure_unprotected_path(source)
        ActionExecutor._ensure_unprotected_path(destination)
        confirmation = dict(
            action, source=str(source), destination=str(destination)
        )
        self._request_confirmation(confirmation)
        ActionExecutor._reject_reparse_points(source, "source")
        ActionExecutor._reject_reparse_points(destination, "destination")
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(destination))
        return "Файл перемещён в {}.".format(destination)

    def _delete_file(self, action):
        path = self._absolute_path(
            action.get("path"), reject_reparse_points=True
        )
        if not path.is_file() or path.is_symlink():
            raise ValueError("Удаление разрешено только для обычного файла, не папки.")
        ActionExecutor._ensure_unprotected_path(path)
        self._request_confirmation(dict(action, path=str(path)))
        ActionExecutor._reject_reparse_points(path, "path")
        if platform.system() != "Windows":
            raise OSError("Перемещение файлов в корзину поддерживается только в Windows.")
        from win32com.shell import shell, shellcon

        result, aborted = shell.SHFileOperation(
            (
                0,
                shellcon.FO_DELETE,
                str(path),
                None,
                shellcon.FOF_ALLOWUNDO
                | shellcon.FOF_NOCONFIRMATION
                | shellcon.FOF_NOERRORUI,
            )
        )
        if result or aborted:
            raise OSError("Windows не смогла переместить файл в корзину (код {}).".format(result))
        return "Файл перемещён в корзину: {}".format(path)

    @staticmethod
    def _resolve_known_windows_app(name):
        local = os.environ.get("LOCALAPPDATA")
        roaming = os.environ.get("APPDATA")
        program_files = os.environ.get("PROGRAMFILES")
        program_files_x86 = os.environ.get("PROGRAMFILES(X86)")

        def candidate(root, *parts):
            return Path(root, *parts) if root else None

        candidates = []
        if name == "discord":
            for root in (
                candidate(local, "Discord"),
                candidate(local, "Programs", "Discord"),
            ):
                if root:
                    candidates.extend(root.glob("app-*/Discord.exe"))
                    candidates.append(root / "Discord.exe")
        elif name == "telegram":
            candidates.extend(
                path
                for path in (
                    candidate(roaming, "Telegram Desktop", "Telegram.exe"),
                    candidate(local, "Telegram Desktop", "Telegram.exe"),
                    candidate(local, "Programs", "Telegram Desktop", "Telegram.exe"),
                    candidate(program_files, "Telegram Desktop", "Telegram.exe"),
                    candidate(program_files_x86, "Telegram Desktop", "Telegram.exe"),
                )
                if path
            )
        elif name == "steam":
            candidates.extend(
                path
                for path in (
                    candidate(program_files_x86, "Steam", "steam.exe"),
                    candidate(program_files, "Steam", "steam.exe"),
                )
                if path
            )
        elif name == "spotify":
            candidates.extend(
                path
                for path in (
                    candidate(roaming, "Spotify", "Spotify.exe"),
                    candidate(local, "Microsoft", "WindowsApps", "Spotify.exe"),
                    candidate(local, "Programs", "Spotify", "Spotify.exe"),
                    candidate(program_files, "Spotify", "Spotify.exe"),
                    candidate(program_files_x86, "Spotify", "Spotify.exe"),
                )
                if path
            )
        elif name == "chrome":
            candidates.extend(
                path
                for path in (
                    candidate(program_files, "Google", "Chrome", "Application", "chrome.exe"),
                    candidate(
                        program_files_x86, "Google", "Chrome", "Application", "chrome.exe"
                    ),
                    candidate(local, "Google", "Chrome", "Application", "chrome.exe"),
                )
                if path
            )
        elif name == "msedge":
            candidates.extend(
                path
                for path in (
                    candidate(
                        program_files, "Microsoft", "Edge", "Application", "msedge.exe"
                    ),
                    candidate(
                        program_files_x86, "Microsoft", "Edge", "Application", "msedge.exe"
                    ),
                    candidate(local, "Microsoft", "Edge", "Application", "msedge.exe"),
                )
                if path
            )
        elif name == "zoom":
            candidates.extend(
                path
                for path in (
                    candidate(roaming, "Zoom", "bin", "Zoom.exe"),
                    candidate(local, "Zoom", "bin", "Zoom.exe"),
                    candidate(local, "Programs", "Zoom", "bin", "Zoom.exe"),
                    candidate(program_files, "Zoom", "bin", "Zoom.exe"),
                    candidate(program_files_x86, "Zoom", "bin", "Zoom.exe"),
                )
                if path
            )
        elif name == "teams":
            candidates.extend(
                path
                for path in (
                    candidate(local, "Microsoft", "Teams", "current", "Teams.exe"),
                    candidate(local, "Microsoft", "WindowsApps", "ms-teams.exe"),
                    candidate(program_files, "WindowsApps", "MSTeams_8wekyb3d8bbwe", "ms-teams.exe"),
                )
                if path
            )

        existing = [path for path in candidates if path.is_file()]
        if not existing:
            return None
        selected = max(existing, key=lambda path: path.stat().st_mtime)
        return str(selected)

    @staticmethod
    def _open_url(action):
        url = action.get("url")
        if not isinstance(url, str) or not url.startswith(("https://", "http://")):
            raise ValueError("Разрешены только HTTP- и HTTPS-ссылки.")
        if not webbrowser.open(url):
            raise RuntimeError("Не удалось открыть ссылку в браузере.")
        return "Ссылка открыта."

    @staticmethod
    def _hotkey(action):
        import pyautogui

        keys = action.get("keys")
        if not isinstance(keys, list) or not all(isinstance(key, str) for key in keys):
            raise ValueError("Недопустимый список клавиш для hotkey.")
        normalized_keys = tuple(key.lower() for key in keys)
        if normalized_keys not in SAFE_HOTKEYS:
            raise ValueError("Эта комбинация клавиш не входит в список безопасных.")
        pyautogui.hotkey(*normalized_keys)
        return "Комбинация клавиш отправлена."

    def _sequence(self, action):
        steps = action.get("steps")
        if not isinstance(steps, list) or not 1 <= len(steps) <= 10:
            raise ValueError("sequence должен содержать от 1 до 10 действий.")
        results = []
        for step in steps:
            results.append(self.execute(step))
        return "Последовательность выполнена: {}".format("; ".join(results))

    @staticmethod
    def _telemetry(action):
        del action
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage(os.path.abspath(os.sep))
        lines = [
            "Доклад по системе, сэр.",
            "Загрузка CPU: {}%".format(psutil.cpu_percent(interval=0.25)),
            "ОЗУ: {:.1f}% ({:.1f} из {:.1f} ГБ)".format(
                memory.percent, memory.used / (1024 ** 3), memory.total / (1024 ** 3)
            ),
            "Системный диск: {:.1f}% занято".format(disk.percent),
        ]
        return "\n".join(lines)

    def _mute_voice(self, action):
        enabled = action.get("enabled")
        if not isinstance(enabled, bool):
            raise ValueError("mute_voice требует логическое поле enabled.")
        if self.voice is None:
            raise RuntimeError("Голосовая подсистема недоступна.")
        self.voice.set_silent(enabled)
        return "Тихий режим {}.".format("включён" if enabled else "выключен")
