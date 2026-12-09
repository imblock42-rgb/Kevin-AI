import hashlib
import json
import os
import psutil
import queue
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import tkinter as tk
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from tkinter import messagebox, ttk

import pythoncom
import pywintypes
import win32com.client


REPOSITORY = "imblock42-rgb/Kevin-AI"
LATEST_RELEASE_URL = (
    "https://api.github.com/repos/{}/releases/latest".format(REPOSITORY)
)
PACKAGE_NAME = "Kevin-Portable.zip"
CHECKSUMS_NAME = "SHA256SUMS.txt"
EXECUTABLE_NAME = "Kevin.exe"
VERSION_FILENAME = ".kevin-version"
USER_FILES_TO_PRESERVE = ("commands.json", "assistant_settings.json")
MAX_CHECKSUMS_BYTES = 64 * 1024
MAX_PACKAGE_BYTES = 2_000_000_000
MAX_UNPACKED_BYTES = 4_000_000_000
MAX_ARCHIVE_ENTRIES = 50_000
ALLOWED_GITHUB_HOSTS = {"api.github.com", "github.com"}
GITHUB_CONTENT_HOST_SUFFIX = ".githubusercontent.com"


def _validate_github_url(url):
    try:
        parsed = urllib.parse.urlsplit(url)
        hostname = (parsed.hostname or "").casefold()
        port = parsed.port
    except ValueError as error:
        raise ValueError("Некорректный адрес загрузки GitHub.") from error
    if (
        parsed.scheme.casefold() != "https"
        or parsed.username
        or parsed.password
        or port not in (None, 443)
        or not (
            hostname in ALLOWED_GITHUB_HOSTS
            or hostname.endswith(GITHUB_CONTENT_HOST_SUFFIX)
        )
    ):
        raise ValueError("Разрешены только HTTPS-загрузки с доменов GitHub.")
    return url


class _GitHubRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, file_pointer, code, message, headers, new_url):
        _validate_github_url(new_url)
        return super().redirect_request(
            request, file_pointer, code, message, headers, new_url
        )


def _open_github_url(request, timeout):
    _validate_github_url(request.full_url)
    opener = urllib.request.build_opener(_GitHubRedirectHandler())
    return opener.open(request, timeout=timeout)


def _read_remote(url, max_bytes, accept):
    request = urllib.request.Request(
        _validate_github_url(url),
        headers={
            "Accept": accept,
            "User-Agent": "Kevin-AI-Release-Downloader",
        },
    )
    with _open_github_url(request, timeout=45) as response:
        _validate_github_url(response.geturl())
        content_length = response.headers.get("Content-Length")
        if content_length:
            try:
                if int(content_length) > max_bytes:
                    raise ValueError("Ответ сервера превышает допустимый размер.")
            except ValueError as error:
                raise ValueError("Некорректный размер ответа GitHub.") from error
        content = response.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise ValueError("Ответ сервера превышает допустимый размер.")
    return content


def _release_asset(assets, name, maximum_size):
    matches = [
        asset for asset in assets
        if isinstance(asset, dict) and asset.get("name") == name
    ]
    if len(matches) != 1:
        raise ValueError("В последнем релизе отсутствует ресурс {}.".format(name))
    asset = matches[0]
    url = asset.get("browser_download_url")
    size = asset.get("size")
    if not isinstance(url, str) or not isinstance(size, int) or size <= 0:
        raise ValueError("Метаданные ресурса {} некорректны.".format(name))
    if size > maximum_size:
        raise ValueError("Ресурс {} превышает допустимый размер.".format(name))
    _validate_github_url(url)
    return {"url": url, "size": size}


def get_latest_release():
    content = _read_remote(
        LATEST_RELEASE_URL,
        max_bytes=1024 * 1024,
        accept="application/vnd.github+json",
    )
    try:
        release = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("GitHub вернул некорректные данные релиза.") from error
    if not isinstance(release, dict):
        raise ValueError("GitHub вернул некорректные данные релиза.")
    tag = release.get("tag_name")
    assets = release.get("assets")
    if (
        not isinstance(tag, str)
        or not tag.strip()
        or len(tag) > 128
        or any(ord(character) < 32 for character in tag)
        or not isinstance(assets, list)
    ):
        raise ValueError("Метаданные последнего релиза некорректны.")
    return (
        tag,
        _release_asset(assets, PACKAGE_NAME, MAX_PACKAGE_BYTES),
        _release_asset(assets, CHECKSUMS_NAME, MAX_CHECKSUMS_BYTES),
    )


def parse_checksum_manifest(content, asset_name):
    try:
        text = content.decode("ascii")
    except UnicodeDecodeError as error:
        raise ValueError("Файл контрольных сумм должен быть в ASCII.") from error
    expected = []
    for line in text.splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"([0-9a-fA-F]{64})[ \t]+\*?([A-Za-z0-9_.-]+)", line.strip())
        if not match:
            raise ValueError("Файл контрольных сумм имеет неверный формат.")
        if match.group(2) == asset_name:
            expected.append(match.group(1).casefold())
    if len(expected) != 1:
        raise ValueError("Контрольная сумма {} отсутствует или повторяется.".format(asset_name))
    return expected[0]


def _download_to_path(url, destination, expected_size):
    request = urllib.request.Request(
        _validate_github_url(url),
        headers={"User-Agent": "Kevin-AI-Release-Downloader"},
    )
    digest = hashlib.sha256()
    downloaded = 0
    with _open_github_url(request, timeout=90) as response:
        _validate_github_url(response.geturl())
        content_length = response.headers.get("Content-Length")
        if content_length and int(content_length) != expected_size:
            raise ValueError("Размер ресурса не совпадает с метаданными релиза.")
        with destination.open("xb") as output:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                downloaded += len(chunk)
                if downloaded > expected_size or downloaded > MAX_PACKAGE_BYTES:
                    raise ValueError("Загружаемый ресурс превышает допустимый размер.")
                digest.update(chunk)
                output.write(chunk)
    if downloaded != expected_size:
        raise ValueError("Загружен неполный файл релиза.")
    return digest.hexdigest()


def _archive_member_path(member_name, destination):
    normalized = member_name.replace("\\", "/")
    if not normalized or normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
        raise ValueError("Архив содержит абсолютный путь.")
    is_directory = normalized.endswith("/")
    relative_name = normalized.rstrip("/")
    parts = relative_name.split("/")
    if not relative_name or any(part in ("", ".", "..") for part in parts):
        raise ValueError("Архив содержит небезопасный путь.")
    for part in parts:
        if (
            any(ord(character) < 32 for character in part)
            or any(character in '<>:"|?*' for character in part)
            or part.endswith((" ", "."))
        ):
            raise ValueError("Архив содержит недопустимое имя файла.")
        device_name = part.split(".", 1)[0].upper()
        if (
            device_name in {"CON", "PRN", "AUX", "NUL"}
            or re.fullmatch(r"(COM|LPT)[1-9]", device_name)
        ):
            raise ValueError("Архив содержит зарезервированное имя Windows.")
    target = destination.joinpath(*PurePosixPath(relative_name).parts)
    root = destination.resolve()
    resolved_target = target.resolve(strict=False)
    if not resolved_target.is_relative_to(root):
        raise ValueError("Архив содержит путь за пределы папки установки.")
    return target, is_directory


def extract_archive_safely(archive_path, destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    entries = []
    seen_paths = set()
    total_size = 0
    with zipfile.ZipFile(archive_path, "r") as archive:
        members = archive.infolist()
        if len(members) > MAX_ARCHIVE_ENTRIES:
            raise ValueError("Архив содержит слишком много файлов.")
        for member in members:
            if member.flag_bits & 0x1:
                raise ValueError("Зашифрованные ZIP-архивы не поддерживаются.")
            target, is_directory = _archive_member_path(member.filename, destination)
            key = str(target.resolve(strict=False).relative_to(root)).casefold()
            if key in seen_paths:
                raise ValueError("Архив содержит повторяющиеся пути.")
            seen_paths.add(key)
            mode = member.external_attr >> 16
            file_type = stat.S_IFMT(mode)
            if stat.S_ISLNK(mode) or file_type not in (
                0,
                stat.S_IFREG,
                stat.S_IFDIR,
            ):
                raise ValueError("Архив содержит ссылку или специальный файл.")
            if is_directory != (file_type == stat.S_IFDIR) and file_type:
                raise ValueError("Тип файла в ZIP-архиве не совпадает с его путём.")
            if is_directory and member.file_size:
                raise ValueError("Архив содержит некорректную запись папки.")
            total_size += member.file_size
            if total_size > MAX_UNPACKED_BYTES:
                raise ValueError("Распакованный архив превышает допустимый размер.")
            entries.append((member, target, is_directory))

        files = {
            str(target.resolve(strict=False).relative_to(root)).casefold()
            for _, target, is_directory in entries
            if not is_directory
        }
        for file_path in files:
            parent = PurePosixPath(file_path).parent
            while str(parent) != ".":
                if str(parent).casefold() in files:
                    raise ValueError("Архив содержит конфликтующие пути.")
                parent = parent.parent

        for member, target, is_directory in entries:
            if is_directory:
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            written = 0
            with archive.open(member, "r") as source, target.open("xb") as output:
                while True:
                    chunk = source.read(1024 * 1024)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > member.file_size:
                        raise ValueError("Файл в архиве превышает заявленный размер.")
                    output.write(chunk)
            if written != member.file_size:
                raise ValueError("Файл в архиве имеет неверный размер.")


def _application_directory():
    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return base / "Programs" / "Kevin"


def _installed_version(install_dir):
    try:
        return (install_dir / VERSION_FILENAME).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise OSError("Не удалось прочитать установленную версию Kevin: {}".format(error)) from error


def _ensure_application_closed(executable):
    expected = os.path.normcase(os.path.abspath(str(executable)))
    for process in psutil.process_iter(["name", "exe"]):
        try:
            details = process.info
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        if str(details.get("name") or "").casefold() != EXECUTABLE_NAME.casefold():
            continue
        process_path = details.get("exe")
        if not process_path or os.path.normcase(os.path.abspath(process_path)) == expected:
            raise RuntimeError("Перед обновлением закройте запущенный Kevin.")


def install_package(archive_path, install_dir, version):
    install_dir = Path(install_dir)
    parent = install_dir.parent
    parent.mkdir(parents=True, exist_ok=True)
    if install_dir.exists():
        _ensure_application_closed(install_dir / EXECUTABLE_NAME)

    staging = Path(tempfile.mkdtemp(prefix=".Kevin-staging-", dir=str(parent)))
    backup = parent / (".Kevin-backup-" + next(tempfile._get_candidate_names()))
    moved_existing = False
    try:
        extract_archive_safely(archive_path, staging)
        executable = staging / EXECUTABLE_NAME
        if not executable.is_file() or not (staging / "_internal").is_dir():
            raise ValueError("Архив релиза не содержит полного приложения Kevin.")
        if install_dir.is_dir():
            for filename in USER_FILES_TO_PRESERVE:
                current = install_dir / filename
                if current.is_file():
                    shutil.copy2(current, staging / filename)
        (staging / VERSION_FILENAME).write_text(version + "\n", encoding="utf-8")

        if install_dir.exists():
            install_dir.replace(backup)
            moved_existing = True
        try:
            staging.replace(install_dir)
        except OSError:
            if moved_existing and backup.exists() and not install_dir.exists():
                backup.replace(install_dir)
                moved_existing = False
            raise
        if moved_existing:
            shutil.rmtree(backup)
        return install_dir / EXECUTABLE_NAME
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def create_start_menu_shortcut(executable):
    executable = Path(executable).resolve()
    app_data = Path(
        os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))
    )
    shortcut_path = (
        app_data / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Kevin.lnk"
    )
    shortcut_path.parent.mkdir(parents=True, exist_ok=True)
    pythoncom.CoInitialize()
    try:
        shell = win32com.client.Dispatch("WScript.Shell")
        shortcut = shell.CreateShortcut(str(shortcut_path))
        shortcut.TargetPath = str(executable)
        shortcut.WorkingDirectory = str(executable.parent)
        shortcut.IconLocation = "{},0".format(executable)
        shortcut.Description = "Kevin — личный помощник"
        shortcut.Save()
    finally:
        pythoncom.CoUninitialize()
    return shortcut_path


def _sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class KevinDownloader:
    def __init__(self, root):
        self.root = root
        self.events = queue.Queue()
        self.root.title("Kevin | Установщик")
        self.root.geometry("480x220")
        self.root.resizable(False, False)
        self.root.configure(bg="#09090B")
        self.root.protocol("WM_DELETE_WINDOW", self.root.destroy)

        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(
            "Kevin.Horizontal.TProgressbar",
            troughcolor="#18181B",
            background="#A1A1AA",
            bordercolor="#27272A",
            lightcolor="#A1A1AA",
            darkcolor="#A1A1AA",
        )

        tk.Label(
            root,
            text="KEVIN",
            bg="#09090B",
            fg="#E4E4E7",
            font=("Consolas", 24, "bold"),
        ).pack(pady=(22, 4))
        self.status = tk.Label(
            root,
            text="Подключение к GitHub Releases",
            bg="#09090B",
            fg="#A1A1AA",
            font=("Consolas", 10),
            wraplength=420,
        )
        self.status.pack(pady=(0, 14))
        self.progress = ttk.Progressbar(
            root,
            mode="indeterminate",
            style="Kevin.Horizontal.TProgressbar",
            length=360,
        )
        self.progress.pack(pady=(0, 16))
        self.button = tk.Button(
            root,
            text="Установить / обновить",
            command=self.start,
            bg="#18181B",
            fg="#F4F4F5",
            activebackground="#27272A",
            activeforeground="#E4E4E7",
            relief="flat",
            font=("Consolas", 10),
            padx=14,
            pady=8,
        )
        self.button.pack()
        self.root.after(100, self._drain_events)

    def start(self):
        self.button.configure(state=tk.DISABLED)
        self.progress.start(12)
        threading.Thread(target=self._install_latest, daemon=True).start()

    def _install_latest(self):
        try:
            self.events.put(("status", "Проверяю последнюю версию..."))
            version, package, checksums_asset = get_latest_release()
            install_dir = _application_directory()
            executable = install_dir / EXECUTABLE_NAME
            if executable.is_file() and _installed_version(install_dir) == version:
                self.events.put(("status", "Kevin уже обновлён. Запускаю..."))
            else:
                if executable.exists():
                    _ensure_application_closed(executable)
                with tempfile.TemporaryDirectory(prefix="kevin-release-") as directory:
                    temporary = Path(directory)
                    self.events.put(("status", "Загружаю и проверяю пакет..."))
                    checksums = _read_remote(
                        checksums_asset["url"],
                        MAX_CHECKSUMS_BYTES,
                        "text/plain",
                    )
                    expected_hash = parse_checksum_manifest(checksums, PACKAGE_NAME)
                    package_path = temporary / PACKAGE_NAME
                    actual_hash = _download_to_path(
                        package["url"], package_path, package["size"]
                    )
                    if actual_hash != expected_hash:
                        raise ValueError("Контрольная сумма пакета Kevin не совпала.")
                    self.events.put(("status", "Устанавливаю Kevin..."))
                    executable = install_package(package_path, install_dir, version)

            create_start_menu_shortcut(executable)
            subprocess.Popen(
                [str(executable)],
                cwd=str(executable.parent),
                shell=False,
            )
            self.events.put(("success", "Kevin установлен и запущен."))
        except (
            json.JSONDecodeError,
            urllib.error.URLError,
            TimeoutError,
            OSError,
            ValueError,
            RuntimeError,
            zipfile.BadZipFile,
            pywintypes.com_error,
        ) as error:
            self.events.put(("error", str(error)))

    def _drain_events(self):
        try:
            while True:
                kind, text = self.events.get_nowait()
                if kind == "status":
                    self.status.configure(text=text)
                elif kind == "success":
                    self.progress.stop()
                    self.status.configure(text=text)
                    self.root.after(1200, self.root.destroy)
                else:
                    self.progress.stop()
                    self.button.configure(state=tk.NORMAL)
                    self.status.configure(text="Не удалось завершить установку.")
                    messagebox.showerror("Kevin | Ошибка установки", text, parent=self.root)
        except queue.Empty:
            pass
        self.root.after(100, self._drain_events)


def main():
    root = tk.Tk()
    KevinDownloader(root)
    root.mainloop()


if __name__ == "__main__":
    main()
