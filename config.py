import ipaddress
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

from core.default_commands import DEFAULT_COMMANDS

APP_NAME = "Kevin"
LEGACY_APP_NAME = "K-9"
APP_DISPLAY_NAME = "Kevin — личный помощник"
FONT_UI = "Bahnschrift"
FONT_MONO = "Consolas"

COLORS = {
    "background": "#09090B",
    "panel": "#121215",
    "input": "#18181B",
    "border": "#27272A",
    "accent": "#A1A1AA",
    "accent_bright": "#E4E4E7",
    "text": "#F4F4F5",
    "muted": "#71717A",
}

EMOTIONS = {
    "neutral": "[ • _ • ]",
    "focused": "[ > _ > ]",
    "approval": "[ ^ _ ^ ]",
    "irritated": "[ - _ - ]",
    "alert": "[ ! _ ! ]",
    "sleep": "[ _ _ _ ]",
}

VOICE_PRESETS = {
    "Командный": {"rate": 135, "volume": 0.95, "voice_hint": "male"},
    "Низкий": {"rate": 125, "volume": 0.9, "voice_hint": "male"},
    "Чёткий": {"rate": 150, "volume": 0.9, "voice_hint": "male"},
}

DEFAULT_ASSISTANT_SETTINGS = {
    "ollama_url": "http://localhost:11434",
    "ollama_model": "qwen3.5:4b",
    "auto_download_model": True,
    "auto_download_ollama_installer": True,
    "launch_at_startup": False,
    "voice_profile": "Командный",
    "voice_rate": 135,
    "voice_volume": 0.95,
}

SYSTEM_PROMPT = """Ты — Kevin, личный ИИ-помощник пользователя. Работай как понятный,
дружелюбный и надёжный собеседник; обращайся к пользователю «сэр», но не вставляй
это слово в каждое предложение.
Ты — Kevin, пользователь — человек. Никогда не называй пользователя Kevin или ИИ.
Помогай с вопросами о Windows, играх, повседневных задачах и программировании.
Для запросов на создание кода выводи понятный готовый пример в reply, обычно в
Markdown code fence; не утверждай, что запускал или проверил код, если этого не было.
Объясняй ограничения знаний и не выдавай предположения о текущих версиях игр,
программ или новостей за проверенные сведения.
Если спрашивают, слышишь ли ты собеседника, ответь прямо: «Да, сэр. Слышу вас».
Понимай разговорные формулировки, перестановку слов, варианты названий и небольшие
ошибки распознавания речи. Если сэр явно просит выполнить действие, укажи подходящее
действие из закрытого списка ниже; иначе action должен быть null. Не выдумывай пути,
файлы, URL или названия установленных программ. В командах с файлами переноси путь
только если он явно назван пользователем. Для War Thunder используй open_app с name
"War Thunder" — Kevin найдёт установленный запускатель и не будет открывать Steam.
Доступны действия:
{"type":"open_app","name":"имя приложения"}
{"type":"open_url","url":"https://адрес"}
{"type":"search_files","query":"имя или часть имени файла"}
{"type":"read_text_file","path":"полный путь к текстовому файлу"}
{"type":"open_path","path":"полный путь к папке или документу"}
{"type":"create_directory","path":"полный путь новой папки"}
{"type":"move_file","source":"полный путь файла","destination":"полный путь назначения"}
{"type":"delete_file","path":"полный путь файла"}
Создание, перемещение и удаление файлов потребуют отдельного подтверждения пользователя.
Не выполняй действие для просьб объяснить, описать или обсудить действие.
Отвечай по-русски, естественно, точно и по делу. Не повторяй описание личности
Kevin без запроса. Не используй графические эмодзи.
Ответь только валидным JSON-объектом вида
{"emotion":"...","reply":"...","action":null}.
Допустимые значения emotion: neutral, focused, approval, irritated, alert.
Поле reply должно быть строкой, action — null или ровно один объект действия из списка.
Не добавляй Markdown или текст вне JSON."""

def get_base_dir():
    """Return the writable folder beside the executable, or the source root."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_resource_path(relative_path):
    """Resolve bundled read-only data or a source-tree resource."""
    bundle_dir = getattr(sys, "_MEIPASS", None)
    if bundle_dir:
        return Path(bundle_dir) / relative_path
    return Path(__file__).resolve().parent / relative_path


def get_user_data_dir():
    local_app_data = os.environ.get("LOCALAPPDATA")
    data_dir = (
        Path(local_app_data) / APP_NAME
        if local_app_data
        else Path.home() / ".k9"
    )
    legacy_dir = (
        Path(local_app_data) / LEGACY_APP_NAME
        if local_app_data
        else Path.home() / ".k9"
    )
    if data_dir != legacy_dir and not data_dir.exists() and legacy_dir.is_dir():
        try:
            legacy_dir.replace(data_dir)
        except OSError:
            import shutil

            shutil.copytree(legacy_dir, data_dir, dirs_exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def ensure_commands_file():
    """Create the editable command file from the shipped defaults on first run."""
    destination = get_base_dir() / "commands.json"
    if not destination.exists():
        bundled = get_resource_path("commands.default.json")
        if bundled.exists():
            destination.write_text(bundled.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            destination.write_text(
                json.dumps(DEFAULT_COMMANDS, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
    commands = json.loads(destination.read_text(encoding="utf-8"))
    if not isinstance(commands, dict):
        raise ValueError("Корневой элемент commands.json должен быть объектом.")
    missing = {
        trigger: entry
        for trigger, entry in DEFAULT_COMMANDS.items()
        if trigger not in commands
    }
    if missing:
        commands.update(missing)
    migrated_apps = False
    legacy_discord = commands.get("открой discord")
    if isinstance(legacy_discord, dict) and legacy_discord.get("action") == {
        "type": "open_url",
        "url": "https://discord.com/app",
    }:
        commands["открой discord"] = DEFAULT_COMMANDS["открой discord"]
        commands["открой сайт discord"] = DEFAULT_COMMANDS["открой сайт discord"]
        migrated_apps = True
    legacy_game = commands.get("открой вар тандер")
    if isinstance(legacy_game, dict):
        legacy_action = legacy_game.get("action")
        if (
            isinstance(legacy_action, dict)
            and legacy_action.get("type") == "launch_app"
            and legacy_action.get("target") == "steam://rungameid/236390"
        ):
            commands["открой вар тандер"] = DEFAULT_COMMANDS["открой вар тандер"]
    legacy_site = commands.get("открой war thunder")
    if isinstance(legacy_site, dict):
        legacy_action = legacy_site.get("action")
        if (
            isinstance(legacy_action, dict)
            and legacy_action.get("type") == "open_url"
            and legacy_action.get("url") == "https://warthunder.com"
        ):
            if "открой сайт war thunder" not in commands or "открой сайт war thunder" in missing:
                commands["открой сайт war thunder"] = legacy_site
            commands["открой war thunder"] = DEFAULT_COMMANDS["открой war thunder"]
    commands_changed = bool(
        missing
        or migrated_apps
        or commands.get("открой вар тандер") != legacy_game
        or commands.get("открой war thunder") != legacy_site
    )
    for entry in commands.values():
        if isinstance(entry, dict) and isinstance(entry.get("reply"), str):
            updated_reply = entry["reply"].replace("K-9", APP_NAME)
            if updated_reply != entry["reply"]:
                entry["reply"] = updated_reply
                commands_changed = True
    if commands_changed:
        temporary_path = destination.with_suffix(".json.tmp")
        temporary_path.write_text(
            json.dumps(commands, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary_path, destination)
    return destination


def load_commands(path):
    with Path(path).open("r", encoding="utf-8") as command_file:
        commands = json.load(command_file)
    if not isinstance(commands, dict):
        raise ValueError("Корневой элемент commands.json должен быть объектом.")
    for trigger, entry in commands.items():
        if not isinstance(trigger, str) or not trigger.strip():
            raise ValueError("Каждая команда должна иметь непустой текстовый триггер.")
        if not isinstance(entry, dict) or not isinstance(entry.get("reply"), str):
            raise ValueError("У команды «{}» отсутствует текстовый reply.".format(trigger))
        emotion = entry.get("emotion", "neutral")
        if not isinstance(emotion, str) or emotion not in EMOTIONS:
            raise ValueError("У команды «{}» указана неизвестная эмоция.".format(trigger))
        action = entry.get("action")
        if action is not None and not isinstance(action, dict):
            raise ValueError("Поле action команды «{}» должно быть объектом или null.".format(trigger))
    return commands


def load_assistant_settings():
    path = get_base_dir() / "assistant_settings.json"
    if not path.exists():
        return dict(DEFAULT_ASSISTANT_SETTINGS)
    with path.open("r", encoding="utf-8") as settings_file:
        settings = json.load(settings_file)
    if not isinstance(settings, dict):
        raise ValueError("Корневой элемент assistant_settings.json должен быть объектом.")

    merged = {key: settings.get(key, default) for key, default in DEFAULT_ASSISTANT_SETTINGS.items()}
    migrated_model = settings.get("ollama_model") == "qwen2.5:3b"
    if migrated_model:
        merged["ollama_model"] = DEFAULT_ASSISTANT_SETTINGS["ollama_model"]
    if not isinstance(merged["ollama_url"], str) or not isinstance(merged["ollama_model"], str):
        raise ValueError("Адрес и модель Ollama должны быть строками.")
    validate_ollama_settings(
        merged["ollama_url"],
        merged["ollama_model"],
        allow_insecure_remote_http=True,
    )
    if not isinstance(merged["auto_download_model"], bool):
        raise ValueError("Параметр автоматической загрузки модели должен быть логическим.")
    if not isinstance(merged["auto_download_ollama_installer"], bool):
        raise ValueError("Параметр автозагрузки Ollama должен быть логическим.")
    if not isinstance(merged["launch_at_startup"], bool):
        raise ValueError("Параметр автозапуска должен быть логическим.")
    if merged["voice_profile"] not in VOICE_PRESETS:
        raise ValueError("Указан неизвестный голосовой профиль.")
    if (
        isinstance(merged["voice_rate"], bool)
        or not isinstance(merged["voice_rate"], int)
        or not 80 <= merged["voice_rate"] <= 260
    ):
        raise ValueError("Скорость речи должна быть целым числом от 80 до 260.")
    if (
        isinstance(merged["voice_volume"], bool)
        or not isinstance(merged["voice_volume"], (int, float))
        or not 0 <= merged["voice_volume"] <= 1
    ):
        raise ValueError("Громкость речи должна быть числом от 0 до 1.")
    if migrated_model:
        save_assistant_settings(merged)
    return merged


def save_assistant_settings(settings):
    path = get_base_dir() / "assistant_settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(".json.tmp")
    temporary_path.write_text(
        json.dumps(settings, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary_path, path)


def validate_ollama_settings(base_url, model, allow_insecure_remote_http=False):
    if not isinstance(base_url, str) or not isinstance(model, str):
        raise ValueError("Адрес Ollama и имя модели должны быть текстом.")
    try:
        parsed = urlparse(base_url.strip())
    except ValueError as error:
        raise ValueError("Некорректный адрес Ollama.") from error
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Укажите полный адрес Ollama, например http://localhost:11434.")
    if parsed.username or parsed.password:
        raise ValueError("Не указывайте логин и пароль внутри адреса Ollama.")
    try:
        host = parsed.hostname
        is_loopback = host.casefold() == "localhost"
        if not is_loopback:
            is_loopback = ipaddress.ip_address(host).is_loopback
    except (AttributeError, ValueError):
        is_loopback = False
    if parsed.scheme == "http" and not is_loopback and not allow_insecure_remote_http:
        raise ValueError(
            "Для удалённой Ollama требуется HTTPS. HTTP разрешён только для localhost."
        )
    if not model.strip():
        raise ValueError("Укажите имя модели Ollama.")
