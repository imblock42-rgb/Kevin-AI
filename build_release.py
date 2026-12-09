import hashlib
import shutil
import tempfile
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
RELEASE_DIR = ROOT / "dist" / "release"
APP_DIR = ROOT / "dist" / "Kevin"
LOADER_EXE = ROOT / "dist" / "Kevin-Downloader.exe"

EXCLUDED_NAMES = {
    ".env",
    ".kevin-version",
    "assistant_settings.json",
    "commands.json",
    "privacy_consent.json",
}
EXCLUDED_SUFFIXES = {".log", ".onnx", ".tmp", ".temp"}


def _include_app_file(path):
    name = path.name.casefold()
    return (
        name not in EXCLUDED_NAMES
        and not name.endswith(".onnx.json")
        and path.suffix.casefold() not in EXCLUDED_SUFFIXES
    )


def build_portable_archive(app_dir, archive_path):
    app_dir = Path(app_dir).resolve()
    archive_path = Path(archive_path)
    if not (app_dir / "Kevin.exe").is_file():
        raise FileNotFoundError("Не найден dist\\Kevin\\Kevin.exe.")
    if not (app_dir / "_internal").is_dir():
        raise FileNotFoundError("Не найдена папка dist\\Kevin\\_internal.")

    files = []
    for path in sorted(app_dir.rglob("*")):
        if path.is_symlink():
            raise ValueError("Сборка содержит символическую ссылку: {}".format(path))
        if path.is_file() and _include_app_file(path):
            files.append(path)
    if not any(path.name == "commands.default.json" for path in files):
        raise FileNotFoundError("В сборке отсутствует commands.default.json.")
    if not any(path == app_dir / "Kevin.exe" for path in files):
        raise ValueError("Kevin.exe исключён из portable-пакета.")

    archive_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        prefix=archive_path.name + ".",
        suffix=".tmp",
        dir=str(archive_path.parent),
        delete=False,
    ) as temporary:
        temporary_path = Path(temporary.name)
    try:
        with zipfile.ZipFile(
            temporary_path,
            "w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=6,
            allowZip64=True,
        ) as archive:
            for path in files:
                archive.write(path, path.relative_to(app_dir).as_posix())
        with zipfile.ZipFile(temporary_path, "r") as archive:
            names = set(archive.namelist())
            if "Kevin.exe" not in names or not any(
                name.endswith("/commands.default.json") for name in names
            ):
                raise ValueError("В portable-пакете отсутствуют обязательные файлы.")
            if any(Path(name).name.casefold() in EXCLUDED_NAMES for name in names):
                raise ValueError("В portable-пакет попали пользовательские данные.")
        temporary_path.replace(archive_path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()
    return archive_path


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_checksum_manifest(paths, manifest_path):
    paths = sorted((Path(path) for path in paths), key=lambda path: path.name.casefold())
    if not paths or len({path.name.casefold() for path in paths}) != len(paths):
        raise ValueError("Список файлов для контрольных сумм пуст или содержит повторы.")
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError("Не найден файл релиза: {}".format(path))
    manifest_path = Path(manifest_path)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    content = "".join(
        "{}  {}\n".format(sha256_file(path), path.name)
        for path in paths
    )
    temporary_path = manifest_path.with_name(manifest_path.name + ".tmp")
    temporary_path.write_text(content, encoding="ascii", newline="\n")
    temporary_path.replace(manifest_path)
    return manifest_path


def _copy_file_atomic(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = destination.with_name(destination.name + ".tmp")
    try:
        shutil.copy2(source, temporary_path)
        temporary_path.replace(destination)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def build_release_assets():
    if not LOADER_EXE.is_file():
        raise FileNotFoundError(
            "Сначала соберите загрузчик: pyinstaller kevin-loader.spec --clean."
        )
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    archive_path = build_portable_archive(
        APP_DIR,
        RELEASE_DIR / "Kevin-Portable.zip",
    )
    loader_path = RELEASE_DIR / "Kevin-Downloader.exe"
    _copy_file_atomic(LOADER_EXE, loader_path)
    manifest_path = write_checksum_manifest(
        (archive_path, loader_path),
        RELEASE_DIR / "SHA256SUMS.txt",
    )
    return archive_path, loader_path, manifest_path


if __name__ == "__main__":
    for asset in build_release_assets():
        print(asset)
