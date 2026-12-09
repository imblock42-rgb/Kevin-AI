import json
import logging
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import PureWindowsPath

from config import (
    SYSTEM_PROMPT,
    VOICE_PRESETS,
    load_assistant_settings,
    load_commands,
    save_assistant_settings,
    validate_ollama_settings,
)
from core.command_matcher import match_command


class Brain:
    def __init__(self, commands_path):
        self.commands_path = commands_path
        self._commands_lock = threading.Lock()
        self._settings_lock = threading.Lock()
        self._dialogue_lock = threading.Lock()
        self._settings = load_assistant_settings()
        self._history = []

    def get_ollama_settings(self):
        with self._settings_lock:
            return dict(self._settings)

    def get_command_count(self):
        with self._commands_lock:
            return len(load_commands(self.commands_path))

    def configure_ollama(
        self,
        ollama_url,
        ollama_model,
        auto_download_model=None,
        auto_download_ollama_installer=None,
    ):
        validate_ollama_settings(ollama_url, ollama_model)
        with self._settings_lock:
            settings = dict(self._settings)
            settings["ollama_url"] = ollama_url.strip().rstrip("/")
            settings["ollama_model"] = ollama_model.strip()
            if auto_download_model is not None:
                if not isinstance(auto_download_model, bool):
                    raise ValueError("Параметр автоматической загрузки должен быть логическим.")
                settings["auto_download_model"] = auto_download_model
            if auto_download_ollama_installer is not None:
                if not isinstance(auto_download_ollama_installer, bool):
                    raise ValueError("Параметр автозагрузки Ollama должен быть логическим.")
                settings["auto_download_ollama_installer"] = auto_download_ollama_installer
            save_assistant_settings(settings)
            self._settings = settings

    def configure_voice(self, profile, rate, volume):
        if not isinstance(profile, str) or profile not in VOICE_PRESETS:
            raise ValueError("Неизвестный голосовой профиль: {}".format(profile))
        if isinstance(rate, bool) or not isinstance(rate, int) or not 80 <= rate <= 260:
            raise ValueError("Скорость речи должна быть целым числом от 80 до 260.")
        if isinstance(volume, bool) or not isinstance(volume, (int, float)) or not 0 <= volume <= 1:
            raise ValueError("Громкость речи должна быть числом от 0 до 1.")
        with self._settings_lock:
            settings = dict(self._settings)
            settings.update(
                {
                    "voice_profile": profile,
                    "voice_rate": rate,
                    "voice_volume": float(volume),
                }
            )
            save_assistant_settings(settings)
            self._settings = settings

    def configure_startup(self, enabled):
        if not isinstance(enabled, bool):
            raise ValueError("Параметр автозапуска должен быть логическим.")
        from core.autostart import set_startup_enabled

        with self._settings_lock:
            settings = dict(self._settings)
            previous = settings["launch_at_startup"]
            set_startup_enabled(enabled)
            settings["launch_at_startup"] = enabled
            try:
                save_assistant_settings(settings)
            except OSError:
                set_startup_enabled(previous)
                raise
            self._settings = settings

    @staticmethod
    def _normalize(text):
        return " ".join(text.casefold().strip().split())

    def respond(self, user_text):
        normalized = self._normalize(user_text)
        if not normalized:
            return {
                "reply": "Команда не получена, сэр.",
                "emotion": "irritated",
                "source": "local",
                "action": None,
            }

        with self._commands_lock:
            commands = load_commands(self.commands_path)
        command = match_command(normalized, commands)
        if command:
            _trigger, entry = command
            return {
                "reply": self._address_sir(entry["reply"]),
                "emotion": entry.get("emotion", "neutral"),
                "source": "local",
                "action": entry.get("action"),
            }

        if re.fullmatch(r"(?:а\s+)?кто\s+(?:же\s+)?я(?:\s+такой)?[?.!]*", normalized):
            return {
                "reply": "Вы — пользователь, сэр. Я — Kevin, ваш личный помощник.",
                "emotion": "neutral",
                "source": "local",
                "action": None,
            }

        settings = self.get_ollama_settings()
        with self._dialogue_lock:
            response = self._ask_ollama(
                user_text,
                settings["ollama_url"],
                settings["ollama_model"],
                self._history,
            )
            if response.get("source") == "ollama":
                self._history.extend(
                    (
                        {"role": "user", "content": user_text},
                        {"role": "assistant", "content": response["reply"]},
                    )
                )
                self._history = self._history[-8:]
            return response

    def test_connection(self, ollama_url=None, ollama_model=None):
        settings = self.get_ollama_settings()
        selected_url = ollama_url or settings["ollama_url"]
        selected_model = ollama_model or settings["ollama_model"]
        validate_ollama_settings(selected_url, selected_model)
        data = self._ollama_request(selected_url, "api/tags")
        model_entries = data.get("models", [])
        if not isinstance(model_entries, list) or not all(
            isinstance(item, dict) for item in model_entries
        ):
            raise RuntimeError("Ollama вернула некорректный список моделей.")
        models = [item.get("name", "") for item in model_entries]
        if selected_model not in models and "{}:latest".format(selected_model) not in models:
            return "Ollama отвечает. Модель «{}» ещё не загружена.".format(selected_model)
        return "Ollama подключена. Модель «{}» готова.".format(selected_model)

    def pull_ollama_model(self, ollama_url, model, on_progress):
        validate_ollama_settings(ollama_url, model)
        request = urllib.request.Request(
            "{}/api/pull".format(ollama_url.rstrip("/")),
            data=json.dumps({"name": model, "stream": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                for line in response:
                    if not line.strip():
                        continue
                    update = json.loads(line.decode("utf-8"))
                    if not isinstance(update, dict):
                        raise RuntimeError("Ollama вернула некорректный статус загрузки.")
                    if update.get("error"):
                        raise RuntimeError(update["error"])
                    total = update.get("total")
                    completed = update.get("completed")
                    percentage = (
                        min(1.0, completed / total)
                        if isinstance(total, (int, float))
                        and total > 0
                        and isinstance(completed, (int, float))
                        else None
                    )
                    on_progress(update.get("status", "Загрузка модели"), percentage)
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            raise RuntimeError("Ollama вернула HTTP {}: {}".format(error.code, detail)) from error
        except urllib.error.URLError as error:
            raise RuntimeError("Не удалось подключиться к Ollama: {}".format(error.reason)) from error
        except (TimeoutError, json.JSONDecodeError) as error:
            raise RuntimeError("Загрузка модели прервана: {}".format(error)) from error
        return "Модель «{}» загружена.".format(model)

    @staticmethod
    def _ask_ollama(user_text, ollama_url, model, history=()):
        try:
            validate_ollama_settings(ollama_url, model)
            code_request = re.search(
                r"\b(?:код|скрипт|программ|функци|класс|class|function|script)\w*\b",
                user_text,
                flags=re.IGNORECASE,
            )
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                *history,
                {"role": "user", "content": user_text},
            ]
            data = Brain._ollama_request(
                ollama_url,
                "api/chat",
                {
                    "model": model,
                    "stream": False,
                    "format": "json",
                    "think": False,
                    "messages": messages,
                    "keep_alive": "30m",
                    "options": {
                        "temperature": 0.3,
                        "num_ctx": 4096 if code_request else 2048,
                        "num_predict": 1200 if code_request else 320,
                    },
                },
            )
            content = data["message"]["content"]
            response = Brain._parse_reply(content)
            response["source"] = "ollama"
            return response
        except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
            logging.exception("Запрос или ответ Ollama завершился ошибкой")
            return Brain._fallback(
                "Ollama не ответила. Проверьте подключение и наличие загруженной модели: {}".format(error)
            )

    @staticmethod
    def _ollama_request(base_url, endpoint, payload=None):
        request_data = None
        headers = {}
        if payload is not None:
            request_data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            "{}/{}".format(base_url.rstrip("/"), endpoint),
            data=request_data,
            headers=headers,
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            raise RuntimeError("HTTP {}: {}".format(error.code, detail)) from error
        except urllib.error.URLError as error:
            raise RuntimeError(str(error.reason)) from error
        except (TimeoutError, json.JSONDecodeError) as error:
            raise RuntimeError(str(error)) from error
        if not isinstance(data, dict):
            raise RuntimeError("Ollama вернула некорректный ответ.")
        if data.get("error"):
            raise RuntimeError(data["error"])
        return data

    @staticmethod
    def _parse_reply(content):
        cleaned = content.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE)
        data = json.loads(cleaned)
        if not isinstance(data, dict):
            raise ValueError("Ответ Ollama должен быть JSON-объектом.")
        emotion = data.get("emotion")
        reply = data.get("reply")
        allowed = {"neutral", "focused", "approval", "irritated", "alert"}
        if (
            not isinstance(emotion, str)
            or emotion not in allowed
            or not isinstance(reply, str)
            or not reply.strip()
        ):
            raise ValueError("Ответ Ollama не содержит допустимые emotion и reply.")
        reply = Brain._correct_identity(reply.strip())
        return {
            "emotion": emotion,
            "reply": Brain._address_sir(reply),
            "action": Brain._validate_action(data.get("action")),
        }

    @staticmethod
    def _validate_action(action):
        if action is None:
            return None
        if not isinstance(action, dict):
            raise ValueError("Поле action должно быть null или объектом.")

        action_type = action.get("type")
        schemas = {
            "open_app": {"type", "name"},
            "open_url": {"type", "url"},
            "search_files": {"type", "query"},
            "read_text_file": {"type", "path"},
            "open_path": {"type", "path"},
            "create_directory": {"type", "path"},
            "move_file": {"type", "source", "destination"},
            "delete_file": {"type", "path"},
        }
        fields = schemas.get(action_type)
        if fields is None or set(action) != fields:
            raise ValueError("Ответ содержит неподдерживаемое или некорректное действие.")

        result = dict(action)
        for field in fields - {"type"}:
            value = result[field]
            if not isinstance(value, str) or not value.strip() or len(value) > 2048:
                raise ValueError("Поле {} в действии имеет неверный формат.".format(field))
            result[field] = value.strip()

        if action_type == "open_app" and len(result["name"]) > 100:
            raise ValueError("Название приложения слишком длинное.")
        if action_type == "search_files" and (
            len(result["query"]) < 2 or len(result["query"]) > 100
        ):
            raise ValueError("Запрос поиска должен содержать от 2 до 100 символов.")
        if action_type == "open_url":
            parsed_url = urllib.parse.urlparse(result["url"])
            if (
                parsed_url.scheme not in {"http", "https"}
                or not parsed_url.netloc
                or parsed_url.username
                or parsed_url.password
            ):
                raise ValueError("Открывать разрешено только обычные HTTP(S)-ссылки.")
        if action_type in {
            "read_text_file",
            "open_path",
            "create_directory",
            "delete_file",
            "move_file",
        }:
            path_fields = {"source", "destination"} if action_type == "move_file" else {"path"}
            for field in path_fields:
                path = result[field]
                if (
                    path.startswith(("\\\\", "//"))
                    or not PureWindowsPath(path).is_absolute()
                ):
                    raise ValueError("Для файлового действия требуется локальный полный путь.")
        return result

    @staticmethod
    def _correct_identity(reply):
        user_as_assistant = re.search(
            r"\b(?:ты|вы)\s*(?:[—–-]\s*|(?:являешься|являетесь|есть)\s+)?"
            r"(?:k|к)\s*[- ]?\s*9\b|kevin|кевин",
            reply,
            flags=re.IGNORECASE,
        )
        if user_as_assistant:
            return "Я Kevin, ваш личный помощник. Слышу вас, сэр. Чем могу помочь?"
        return reply

    @staticmethod
    def _address_sir(reply):
        if re.search(r"(?<!\w)сэр(?!\w)", reply, flags=re.IGNORECASE):
            return reply
        return "{}, сэр.".format(reply.rstrip(" \t\r\n.!?;:"))

    @staticmethod
    def _fallback(reason):
        logging.error("%s", reason)
        return {
            "reply": "Отказ системы, сэр. Не удалось получить ответ локальной модели.",
            "emotion": "alert",
            "source": "fallback",
            "action": None,
            "log": reason,
        }
