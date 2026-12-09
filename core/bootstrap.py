import os
import shutil
import subprocess
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

from config import get_user_data_dir


OLLAMA_INSTALLER_URL = "https://ollama.com/download/OllamaSetup.exe"
INSTALLER_NAME = "OllamaSetup.exe"


def ollama_installation_present():
    if shutil.which("ollama"):
        return True
    roots = []
    local_app_data = os.environ.get("LOCALAPPDATA")
    program_files = os.environ.get("ProgramFiles")
    if local_app_data:
        roots.append(Path(local_app_data) / "Programs" / "Ollama")
    if program_files:
        roots.append(Path(program_files) / "Ollama")
    executable_names = ("ollama.exe", "ollama app.exe")
    return any((root / name).is_file() for root in roots for name in executable_names)


def download_ollama_installer(on_progress):
    destination_dir = get_user_data_dir() / "downloads"
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination = destination_dir / INSTALLER_NAME
    if destination.is_file() and destination.stat().st_size > 0:
        try:
            verify_ollama_installer(destination)
        except RuntimeError:
            pass
        else:
            on_progress(destination.stat().st_size, destination.stat().st_size, 1.0)
            return destination
    request = urllib.request.Request(
        OLLAMA_INSTALLER_URL,
        headers={"User-Agent": "Kevin personal assistant"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        final_url = urllib.parse.urlparse(response.geturl())
        if final_url.scheme != "https":
            raise RuntimeError("Установщик Ollama должен загружаться по HTTPS.")
        total = response.headers.get("Content-Length")
        total_bytes = int(total) if total and total.isdigit() else None
        downloaded = 0
        descriptor, temporary_name = tempfile.mkstemp(
            prefix="OllamaSetup-",
            suffix=".exe",
            dir=str(destination_dir),
        )
        temporary_path = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "wb") as installer_file:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    installer_file.write(chunk)
                    downloaded += len(chunk)
                    percentage = min(1.0, downloaded / total_bytes) if total_bytes else None
                    on_progress(downloaded, total_bytes, percentage)
            if not temporary_path.is_file() or temporary_path.stat().st_size == 0:
                raise RuntimeError("Сервер загрузил пустой установщик Ollama.")
            verify_ollama_installer(temporary_path)
            os.replace(temporary_path, destination)
        finally:
            if temporary_path.exists():
                temporary_path.unlink()
    return destination


def verify_ollama_installer(installer_path):
    if os.name != "nt":
        raise OSError("Проверка подписи установщика поддерживается только в Windows.")
    installer = Path(installer_path).resolve()
    if not installer.is_file():
        raise FileNotFoundError("Установщик Ollama не найден.")

    system_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    powershell = (
        system_root
        / "System32"
        / "WindowsPowerShell"
        / "v1.0"
        / "powershell.exe"
    )
    if not powershell.is_file():
        raise FileNotFoundError("Не найден Windows PowerShell для проверки подписи.")

    escaped_path = str(installer).replace("'", "''")
    command = (
        "$ErrorActionPreference = 'Stop'; "
        "$signature = Get-AuthenticodeSignature -LiteralPath '{}'; "
        "if ($signature.Status -ne 'Valid' -or "
        "-not $signature.SignerCertificate) {{ exit 2 }}; "
        "$publisher = $signature.SignerCertificate.GetNameInfo("
        "[System.Security.Cryptography.X509Certificates.X509NameType]::SimpleName, $false); "
        "if ($publisher -notmatch '(?i)^Ollama(?:,?\\s+Inc\\.?)?$') {{ exit 2 }}; "
        "Write-Output 'verified'"
    ).format(escaped_path)
    try:
        result = subprocess.run(
            [str(powershell), "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("Проверка подписи установщика превысила лимит времени.") from error
    if result.returncode != 0 or result.stdout.strip() != "verified":
        raise RuntimeError(
            "Подпись установщика недействительна или издатель не подтверждён как Ollama."
        )


def launch_ollama_installer(installer_path):
    installer = Path(installer_path).resolve()
    if not installer.is_file() or installer.name != INSTALLER_NAME:
        raise FileNotFoundError("Официальный установщик Ollama не найден.")
    verify_ollama_installer(installer)
    return subprocess.Popen([str(installer)], shell=False, close_fds=True)
