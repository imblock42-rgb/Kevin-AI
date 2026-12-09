import logging
import queue
import threading
import tkinter as tk
from tkinter import messagebox
from urllib.parse import urlparse

import customtkinter as ctk

from config import APP_DISPLAY_NAME, COLORS, FONT_UI, get_resource_path
from core.bootstrap import (
    download_ollama_installer,
    launch_ollama_installer,
    ollama_installation_present,
)
from core.executor import ActionCancelled
from core.voice import VoiceInputError
from ui.audio_visualizer import AudioVisualizer
from ui.icon_button import IconButton
from ui.license_ui import LicenseNoticesWindow
from ui.privacy_ui import PrivacyPolicyWindow
from ui.settings_page import SettingsPage
from ui.settings_ui import SettingsWindow
from ui.voice_overlay import VoiceOverlay


class MainWindow(ctk.CTk):
    def __init__(
        self,
        commands_path,
        brain,
        executor,
        voice,
        events,
        emotions,
        voice_presets,
    ):
        super().__init__()
        self.commands_path = commands_path
        self.brain = brain
        self.executor = executor
        self.voice = voice
        self.events = events
        self.emotions = emotions
        self.voice_presets = voice_presets
        self._settings_window = None
        self._privacy_window = None
        self._license_window = None
        self._voice_overlay = None
        self._was_minimized = False
        self._listening = False
        self._listen_stop = None
        self._installer_path = None
        self._installer_download_active = False
        self._current_emotion = "neutral"
        self._visualizer_mode = "idle"
        self._chat_rows = []
        self._chat_sequence = 0
        self._request_queue = queue.Queue(maxsize=10)
        self._request_active = False

        ctk.set_appearance_mode("dark")
        self.title(APP_DISPLAY_NAME)
        self.geometry("1160x900")
        self.minsize(840, 620)
        self.configure(fg_color=COLORS["background"])
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Unmap>", self._on_window_unmap, add="+")
        try:
            self.iconbitmap(str(get_resource_path("assets/kevin.ico")))
        except tk.TclError:
            logging.warning("Не удалось установить иконку окна Kevin.")

        self._build_header()
        self._build_pages()
        self.executor.confirmation_handler = self._queue_filesystem_confirmation
        self._set_emotion("neutral")
        self._log("Kevin готов к работе, сэр.")

        self._check_ollama()
        self.after(100, self._drain_events)

    def _build_header(self):
        header = ctk.CTkFrame(self, fg_color=COLORS["panel"], corner_radius=3)
        header.grid(row=0, column=0, padx=16, pady=(14, 8), sticky="ew")
        header.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            header,
            text="KEVIN  //  ЛИЧНЫЙ ПОМОЩНИК",
            text_color=COLORS["accent_bright"],
            font=(FONT_UI, 17, "bold"),
            anchor="w",
        ).grid(row=0, column=0, padx=(16, 10), pady=(10, 2), sticky="w")
        self.status = ctk.CTkLabel(
            header,
            text="[ • _ • ]  СИСТЕМА В ОЖИДАНИИ",
            text_color=COLORS["muted"],
            font=(FONT_UI, 10),
            anchor="w",
        )
        self.status.grid(row=1, column=0, padx=16, pady=(2, 10), sticky="w")
        IconButton(
            header,
            "minimize",
            self._minimize_to_voice_overlay,
            "Игровой голосовой режим",
        ).grid(row=0, column=2, rowspan=2, padx=(4, 0), pady=8)
        IconButton(header, "gear", self._open_settings_page, "Открыть параметры").grid(
            row=0, column=3, rowspan=2, padx=(8, 12), pady=8
        )

    def _build_pages(self):
        self.page_host = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        self.page_host.grid(row=1, column=0, padx=0, pady=0, sticky="nsew")
        self.page_host.grid_columnconfigure(0, weight=1)
        self.page_host.grid_rowconfigure(0, weight=1)

        self.main_page = ctk.CTkFrame(self.page_host, fg_color="transparent", corner_radius=0)
        self.main_page.grid(row=0, column=0, sticky="nsew")
        self.main_page.grid_columnconfigure(0, weight=1)
        for row, weight in ((0, 1), (1, 1), (2, 0)):
            self.main_page.grid_rowconfigure(row, weight=weight)
        self._build_visualizer_panel()
        self._build_console()
        self._build_composer()

        self.settings_page = SettingsPage(
            self.page_host,
            self.brain,
            self.voice,
            self.voice_presets,
            self._show_main_page,
            self._settings_updated,
            self._download_installer,
            self._launch_installer,
            self._open_privacy_policy,
            self._open_license_notices,
            self._open_commands,
        )
        self.settings_page.grid(row=0, column=0, sticky="nsew")
        self.settings_page.grid_remove()

    def _build_visualizer_panel(self):
        panel = ctk.CTkFrame(self.main_page, fg_color=COLORS["panel"], corner_radius=3)
        panel.grid(row=0, column=0, padx=16, pady=(6, 5), sticky="nsew")
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(1, weight=1)
        heading = ctk.CTkFrame(panel, fg_color="transparent")
        heading.grid(row=0, column=0, padx=18, pady=(12, 0), sticky="ew")
        heading.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            heading,
            text="ГОЛОСОВОЙ КАНАЛ  //  KEVIN",
            text_color=COLORS["accent_bright"],
            font=(FONT_UI, 13, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        self.visualizer_state = ctk.CTkLabel(
            heading,
            text="ОЖИДАНИЕ СИГНАЛА",
            text_color=COLORS["muted"],
            font=(FONT_UI, 9),
            anchor="e",
        )
        self.visualizer_state.grid(row=0, column=1, sticky="e")
        self.visualizer = AudioVisualizer(panel, width=900, height=280)
        self.visualizer.grid(row=1, column=0, padx=8, pady=(0, 0), sticky="nsew")

        model_status = ctk.CTkFrame(panel, fg_color="transparent")
        model_status.grid(row=2, column=0, padx=18, pady=(0, 12), sticky="ew")
        model_status.grid_columnconfigure(1, weight=1)
        self.connection_value = ctk.CTkLabel(
            model_status,
            text="OLLAMA  //  ПРОВЕРКА...",
            text_color=COLORS["muted"],
            font=(FONT_UI, 9),
            anchor="w",
        )
        self.connection_value.grid(row=0, column=0, sticky="w")
        self.model_value = ctk.CTkLabel(
            model_status,
            text="qwen3.5:4b",
            text_color=COLORS["muted"],
            font=(FONT_UI, 9),
            anchor="e",
        )
        self.model_value.grid(row=0, column=1, sticky="e")
        settings = self.brain.get_ollama_settings()
        self.model_value.configure(text=settings["ollama_model"])

    def _build_console(self):
        console = ctk.CTkFrame(self.main_page, fg_color=COLORS["panel"], corner_radius=3)
        console.grid(row=1, column=0, padx=16, pady=4, sticky="nsew")
        console.grid_columnconfigure(0, weight=1)
        console.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(
            console,
            text="СЕАНС  //  ЖУРНАЛ ДИАЛОГА",
            text_color=COLORS["accent"],
            font=(FONT_UI, 10, "bold"),
            anchor="w",
        ).grid(row=0, column=0, padx=12, pady=(9, 4), sticky="ew")
        self.chat_list = ctk.CTkScrollableFrame(
            console,
            fg_color=COLORS["background"],
            border_color=COLORS["border"],
            border_width=1,
            corner_radius=3,
        )
        self.chat_list.grid(row=1, column=0, padx=8, pady=(0, 8), sticky="nsew")
        self.chat_list.grid_columnconfigure(0, weight=1)

    def _build_composer(self):
        controls = ctk.CTkFrame(self.main_page, fg_color=COLORS["panel"], corner_radius=3)
        controls.grid(row=2, column=0, padx=16, pady=(6, 4), sticky="ew")
        controls.grid_columnconfigure(0, weight=1)
        self.input = ctk.CTkEntry(
            controls,
            placeholder_text="Введите приказ, сэр...",
            fg_color=COLORS["input"],
            text_color=COLORS["text"],
            placeholder_text_color=COLORS["muted"],
            border_color=COLORS["border"],
            font=(FONT_UI, 13),
            height=46,
        )
        self.input.grid(row=0, column=0, padx=(10, 4), pady=8, sticky="ew")
        self.input.bind("<Return>", lambda _event: self._submit_text())
        self.silence_button = IconButton(
            controls,
            "speaker",
            self._toggle_silence,
            "Включить тихий режим",
            size=46,
        )
        self.silence_button.grid(row=0, column=1, padx=4, pady=6)
        self.mic_button = IconButton(controls, "mic", self._start_listening, "Начать голосовой ввод", size=46)
        self.mic_button.grid(
            row=0, column=2, padx=4, pady=6
        )
        IconButton(controls, "send", self._submit_text, "Отправить приказ", size=46).grid(
            row=0, column=3, padx=(4, 10), pady=6
        )

    def _set_emotion(self, emotion):
        self._current_emotion = emotion if emotion in self.emotions else "neutral"
        labels = {
            "neutral": "СИСТЕМА В ОЖИДАНИИ",
            "focused": "ВЫПОЛНЯЮ ПРИКАЗ",
            "approval": "ЗАДАЧА ВЫПОЛНЕНА",
            "irritated": "ОЖИДАЮ ПРИКАЗ",
            "alert": "ТРЕВОГА / ПРОВЕРЬТЕ ЖУРНАЛ",
            "sleep": "ТИХИЙ РЕЖИМ",
        }
        self.status.configure(
            text="СОСТОЯНИЕ  //  {}".format(labels[self._current_emotion])
        )

    def _set_visualizer_mode(self, mode):
        labels = {
            "idle": "ОЖИДАНИЕ СИГНАЛА",
            "listening": "МИКРОФОН  /  ПРИЁМ",
            "thinking": "ОБРАБОТКА  /  АНАЛИЗ",
            "speaking": "ГОЛОСОВОЙ КАНАЛ  /  АКТИВЕН",
            "alert": "СИГНАЛ ТРЕВОГИ",
            "sleep": "ТИХИЙ РЕЖИМ",
        }
        self._visualizer_mode = mode if mode in labels else "idle"
        self.visualizer.set_mode(self._visualizer_mode)
        self.visualizer_state.configure(text=labels[self._visualizer_mode])

    def _on_window_unmap(self, event):
        if event.widget is self and self.state() == "iconic":
            self.after_idle(self._minimize_to_voice_overlay)

    def _minimize_to_voice_overlay(self):
        if self._voice_overlay is not None and self._voice_overlay.winfo_exists():
            self._voice_overlay.deiconify()
            self._voice_overlay.lift()
            return
        self._was_minimized = True
        self.withdraw()
        self._voice_overlay = VoiceOverlay(
            self,
            self._submit_overlay_text,
            self._start_listening,
            self._restore_main_window,
        )
        self._voice_overlay.set_listening(self._listening)

    def _submit_overlay_text(self, text):
        self._log("СЭР > {}".format(text))
        self._start_task(text)

    def _restore_main_window(self):
        if self._voice_overlay is not None:
            if self._voice_overlay.winfo_exists():
                self._voice_overlay.destroy()
            self._voice_overlay = None
        self.deiconify()
        self.state("normal")
        self.lift()
        self.focus_force()
        self._was_minimized = False

    def _log(self, message):
        roles = {
            "СЭР": ("СЭР  /  ПРИКАЗ", "user"),
            "Kevin": ("KEVIN  /  ОТВЕТ", "assistant"),
            "РАСПОЗНАНО": ("МИКРОФОН  /  РАСПОЗНАНИЕ", "system"),
            "ОТКАЗ": ("СИСТЕМА  /  ПРЕДУПРЕЖДЕНИЕ", "alert"),
            "СИСТЕМА": ("СИСТЕМА  /  СОСТОЯНИЕ", "system"),
            "OLLAMA": ("OLLAMA  /  ЛОКАЛЬНАЯ МОДЕЛЬ", "system"),
        }
        role, separator, body = message.partition(" > ")
        title, kind = roles.get(role, ("СИСТЕМА  /  СОБЫТИЕ", "system"))
        if not separator:
            body = message

        row = ctk.CTkFrame(self.chat_list, fg_color="transparent")
        row.grid(row=self._chat_sequence, column=0, padx=5, pady=4, sticky="ew")
        row.grid_columnconfigure(0, weight=1)
        row.grid_columnconfigure(1, weight=1)
        is_user = kind == "user"
        bubble = ctk.CTkFrame(
            row,
            fg_color=COLORS["input"] if is_user else COLORS["panel"],
            border_color=(
                COLORS["accent"] if kind == "assistant"
                else COLORS["accent_bright"] if kind == "alert"
                else COLORS["border"]
            ),
            border_width=1,
            corner_radius=7,
        )
        bubble.grid(
            row=0,
            column=1 if is_user else 0,
            padx=(62, 2) if is_user else (2, 62),
            sticky="e" if is_user else "w",
        )
        ctk.CTkLabel(
            bubble,
            text=title,
            text_color=COLORS["accent"] if kind != "alert" else COLORS["accent_bright"],
            font=(FONT_UI, 9, "bold"),
            anchor="w",
        ).pack(fill="x", padx=11, pady=(7, 0))
        ctk.CTkLabel(
            bubble,
            text=body,
            text_color=COLORS["text"],
            font=(FONT_UI, 11),
            justify="left",
            anchor="w",
            wraplength=max(320, min(690, self.winfo_width() - 150)),
        ).pack(fill="both", expand=True, padx=11, pady=(3, 8))
        self._chat_rows.append(row)
        self._chat_sequence += 1
        if len(self._chat_rows) > 120:
            self._chat_rows.pop(0).destroy()
        self.chat_list.after_idle(lambda: self.chat_list._parent_canvas.yview_moveto(1.0))
        if kind == "assistant" and self._voice_overlay is not None:
            self._voice_overlay.set_status(body[:240])

    def _submit_text(self):
        text = self.input.get().strip()
        if not text:
            return
        self.input.delete(0, tk.END)
        self._log("СЭР > {}".format(text))
        self._start_task(text)

    def _start_task(self, text):
        if self._voice_overlay is not None:
            self._voice_overlay.set_status("Обрабатываю запрос...")
        try:
            self._request_queue.put_nowait(text)
        except queue.Full:
            self._log("Kevin > Очередь приказов заполнена. Дождитесь выполнения, сэр.")
            return
        self._start_next_request()

    def _start_next_request(self):
        if self._request_active:
            return
        try:
            text = self._request_queue.get_nowait()
        except queue.Empty:
            return
        self._request_active = True
        self._set_emotion("focused")
        self._set_visualizer_mode("thinking")
        threading.Thread(
            target=self._process_request,
            args=(text,),
            name="Kevin-Request",
            daemon=True,
        ).start()

    def _process_request(self, text):
        try:
            result = self.brain.respond(text)
            if result.get("log"):
                self.events.put(("log", result["log"]))
            action = result.get("action")
            if action:
                try:
                    if result.get("source") == "ollama":
                        self.executor.confirm_untrusted_action(action)
                    action_result = self.executor.execute(action)
                    if action_result:
                        result["reply"] = "{}\n{}".format(result["reply"], action_result)
                    if action.get("type") in {"search_files", "read_text_file"}:
                        result["speak"] = False
                except ActionCancelled:
                    result["emotion"] = "neutral"
                    result["reply"] = "Операция отменена. Изменения не внесены, сэр."
                except (OSError, RuntimeError, ValueError) as error:
                    result["emotion"] = "alert"
                    result["reply"] = "Отказ системы, сэр. Действие не выполнено: {}".format(error)
                    self.events.put(("log", "Ошибка действия: {}".format(error)))
            if "```" in result.get("reply", ""):
                result["speak"] = False
            self.events.put(("response", result))
        except (OSError, ValueError) as error:
            logging.exception("Не удалось обработать запрос")
            self.events.put(("error", "Ошибка обработки запроса: {}".format(error)))
        finally:
            self.events.put(("request_finished", None))

    def _start_listening(self):
        if self._listening:
            if self._listen_stop:
                self._listen_stop.set()
                self._log("Kevin > Останавливаю запись, сэр.")
            return
        self._listening = True
        self._listen_stop = threading.Event()
        self.mic_button.set_icon("mic_active")
        self.mic_button.set_tooltip("Остановить запись")
        if self._voice_overlay is not None:
            self._voice_overlay.set_listening(True)
        self._set_emotion("focused")
        self._set_visualizer_mode("listening")
        self._log("Kevin > Слушаю. Говорите, сэр.")
        threading.Thread(
            target=self._listen_worker,
            args=(self._listen_stop,),
            name="Kevin-Listen",
            daemon=True,
        ).start()

    def _listen_worker(self, stop_event):
        try:
            recognized = self.voice.listen(stop_event)
        except VoiceInputError as error:
            self.events.put(("error", "Не удалось распознать речь: {}".format(error)))
        else:
            if recognized.strip():
                self.events.put(("recognized", recognized))
            else:
                self.events.put(("log", "Речь не распознана. Повторите приказ, сэр."))
        finally:
            self.events.put(("listen_finished", None))

    def _check_ollama(self):
        settings = self.brain.get_ollama_settings()
        self.model_value.configure(text=settings["ollama_model"])
        self.connection_value.configure(text="ПРОВЕРКА...")
        threading.Thread(
            target=self._check_ollama_worker,
            args=(settings,),
            name="Kevin-Ollama-Status",
            daemon=True,
        ).start()

    def _check_ollama_worker(self, settings):
        ollama_url = settings["ollama_url"]
        model = settings["ollama_model"]
        try:
            status = self.brain.test_connection(ollama_url, model)
            self.events.put(("ollama_status", status))
            if "ещё не загружена" in status:
                if settings["auto_download_model"]:
                    self.events.put(("model_download_start", status))
                    result = self.brain.pull_ollama_model(
                        ollama_url,
                        model,
                        lambda message, percentage: self.events.put(
                            ("model_download_progress", (message, percentage))
                        ),
                    )
                    self.events.put(("model_download_complete", result))
                else:
                    self.events.put(("model_download_disabled", status))
        except (OSError, RuntimeError, ValueError) as error:
            self.events.put(("ollama_error", str(error)))
            parsed = urlparse(ollama_url)
            is_local = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
            if (
                is_local
                and settings["auto_download_ollama_installer"]
                and not ollama_installation_present()
            ):
                self._installer_download_active = True
                self.events.put(("installer_status", "Ollama не найдена. Скачиваю официальный установщик..."))
                self._download_installer_worker()
            elif is_local and not ollama_installation_present():
                self.events.put(("installer_missing", "Ollama не установлена. Откройте параметры для загрузки."))

    def _download_installer(self):
        if self._installer_download_active:
            self.settings_page.set_ollama_status("Загрузка установщика уже выполняется.")
            return
        self._installer_download_active = True
        self.settings_page.set_ollama_status("Скачиваю официальный установщик Ollama...")
        threading.Thread(
            target=self._download_installer_worker,
            name="Kevin-Ollama-Installer",
            daemon=True,
        ).start()

    def _download_installer_worker(self):
        try:
            installer_path = download_ollama_installer(
                lambda downloaded, total, percentage: self.events.put(
                    ("installer_download_progress", (downloaded, total, percentage))
                )
            )
            self.events.put(("installer_ready", installer_path))
        except (OSError, RuntimeError, ValueError) as error:
            self.events.put(("installer_error", str(error)))
        finally:
            self._installer_download_active = False

    def _launch_installer(self):
        if not self._installer_path:
            self.settings_page.set_ollama_status("Сначала скачайте установщик с сайта Ollama.")
            return
        try:
            launch_ollama_installer(self._installer_path)
        except (OSError, RuntimeError, ValueError) as error:
            messagebox.showerror(
                "Kevin | Установка Ollama",
                "Не удалось запустить установщик:\n{}".format(error),
                parent=self,
            )
            return
        self._log("Установщик Ollama запущен. Подтвердите установку в его окне.")
        self.settings_page.set_ollama_status(
            "Установщик запущен. Завершите установку и проверьте соединение."
        )

    def _drain_events(self):
        while True:
            try:
                event, payload = self.events.get_nowait()
            except queue.Empty:
                break
            if event == "log":
                self._log("СИСТЕМА > {}".format(payload))
            elif event == "response":
                self._log("Kevin > {}".format(payload["reply"]))
                self._set_emotion(payload.get("emotion", "neutral"))
                self._set_visualizer_mode("sleep" if self.voice.silent else "idle")
                if payload.get("speak", True):
                    self.voice.speak(payload["reply"])
            elif event == "recognized":
                self._log("РАСПОЗНАНО > {}".format(payload))
                self._start_task(payload)
            elif event == "error":
                self._log("ОТКАЗ > {}".format(payload))
                self._set_emotion("alert")
                self._set_visualizer_mode("alert")
            elif event == "request_finished":
                self._request_active = False
                self.after_idle(self._start_next_request)
            elif event == "listen_finished":
                self._listening = False
                self._listen_stop = None
                self.mic_button.set_icon("mic")
                self.mic_button.set_tooltip("Начать голосовой ввод")
                if self._voice_overlay is not None:
                    self._voice_overlay.set_listening(False)
                if self._visualizer_mode == "listening":
                    self._set_visualizer_mode("idle")
            elif event == "speaking":
                if payload:
                    self._set_visualizer_mode("speaking")
                    if self._voice_overlay is not None:
                        self._voice_overlay.set_status("Kevin отвечает...")
                elif self._visualizer_mode == "speaking":
                    self._set_visualizer_mode("sleep" if self.voice.silent else "idle")
            elif event == "voice_status":
                self.settings_page.set_voice_status(payload)
            elif event == "filesystem_confirmation":
                self._confirm_filesystem_action(payload)
            elif event == "ollama_status":
                self.connection_value.configure(text="НА СВЯЗИ")
                self._log("OLLAMA > {}".format(payload))
                if "ещё не загружена" in payload:
                    self.connection_value.configure(text="НУЖНА МОДЕЛЬ")
            elif event == "ollama_error":
                self.connection_value.configure(text="НЕТ СОЕДИНЕНИЯ")
                self.settings_page.set_ollama_status("Нет соединения с Ollama: {}".format(payload))
                self._log("OLLAMA > {}".format(payload))
            elif event == "model_download_start":
                self.connection_value.configure(text="ЗАГРУЗКА МОДЕЛИ")
                self.settings_page.set_ollama_status(payload)
                self._log("OLLAMA > Первая загрузка модели началась.")
            elif event == "model_download_progress":
                status, percentage = payload
                progress = "{}%".format(round(percentage * 100)) if percentage is not None else None
                display = "{}{}".format(status, "  " + progress if progress else "")
                self.settings_page.set_ollama_status(display, percentage)
            elif event == "model_download_complete":
                self.connection_value.configure(text="НА СВЯЗИ")
                self.settings_page.set_ollama_status(payload, 1)
                self._log("OLLAMA > {}".format(payload))
            elif event == "model_download_disabled":
                self.connection_value.configure(text="НУЖНА МОДЕЛЬ")
                self.settings_page.set_ollama_status(payload)
            elif event == "installer_status":
                self.connection_value.configure(text="ЗАГРУЗКА OLLAMA")
                self.settings_page.set_ollama_status(payload, 0)
                self._log("OLLAMA > {}".format(payload))
            elif event == "installer_missing":
                self.settings_page.set_ollama_status(payload)
            elif event == "installer_download_progress":
                downloaded, total, percentage = payload
                downloaded_mb = downloaded / (1024 * 1024)
                if total:
                    total_mb = total / (1024 * 1024)
                    status = "Загружаю установщик Ollama: {:.1f} / {:.1f} МБ".format(
                        downloaded_mb, total_mb
                    )
                else:
                    status = "Загружаю установщик Ollama: {:.1f} МБ".format(downloaded_mb)
                self.settings_page.set_ollama_status(status, percentage)
            elif event == "installer_ready":
                self._installer_path = payload
                self.settings_page.set_installer_path(payload)
                self.settings_page.set_ollama_status(
                    "Установщик загружен. Нажмите «Запустить установщик», чтобы продолжить."
                )
                self._log("OLLAMA > Установщик загружен. Требуется подтверждение запуска.")
            elif event == "installer_error":
                self.settings_page.set_ollama_status("Ошибка загрузки установщика: {}".format(payload))
                self.connection_value.configure(text="НЕТ OLLAMA")
                self._log("OLLAMA > Ошибка загрузки установщика: {}".format(payload))
        self.after(100, self._drain_events)

    def _open_settings_page(self):
        self.main_page.grid_remove()
        self.settings_page.grid()
        self.settings_page.tkraise()

    def _open_privacy_policy(self):
        if self._privacy_window is not None and self._privacy_window.winfo_exists():
            self._privacy_window.focus()
            return
        self._privacy_window = PrivacyPolicyWindow(self)

    def _open_license_notices(self):
        if self._license_window is not None and self._license_window.winfo_exists():
            self._license_window.focus()
            return
        try:
            self._license_window = LicenseNoticesWindow(self)
        except OSError as error:
            messagebox.showerror(
                "Kevin | Лицензии",
                "Не удалось открыть сведения о лицензиях:\n{}".format(error),
                parent=self,
            )

    def _queue_filesystem_confirmation(self, request):
        self.events.put(("filesystem_confirmation", request))

    def _confirm_filesystem_action(self, request):
        action = request.action
        action_type = action.get("type")
        if action_type == "delete_file":
            description = "Переместить этот файл в корзину?\n\n{}".format(action.get("path"))
        elif action_type == "move_file":
            description = (
                "Переместить файл? Если папки назначения нет, они будут созданы.\n\n"
                "Откуда:\n{}\n\nКуда:\n{}".format(
                    action.get("source"),
                    action.get("destination"),
                )
            )
        elif action_type == "create_directory":
            description = "Создать эту папку?\n\n{}".format(action.get("path"))
        elif action_type == "open_app":
            description = "Разрешить открыть приложение?\n\n{}".format(action.get("name"))
        elif action_type == "open_url":
            description = "Разрешить открыть этот адрес?\n\n{}".format(action.get("url"))
        elif action_type == "search_files":
            description = (
                "Разрешить поиск имён файлов на подключённых локальных дисках?\n\n"
                "Запрос: {}".format(action.get("query"))
            )
        elif action_type == "read_text_file":
            description = (
                "Разрешить прочитать этот текстовый файл и показать его содержимое "
                "в чате? Содержимое не отправляется в Ollama.\n\n{}".format(
                    action.get("path")
                )
            )
        elif action_type == "open_path":
            description = "Разрешить открыть путь системным приложением?\n\n{}".format(
                action.get("path")
            )
        else:
            request.accepted = False
            request.event.set()
            return
        try:
            request.accepted = messagebox.askyesno(
                "Kevin | Подтверждение действия",
                description,
                icon="warning",
                default="no",
                parent=self,
            )
        except tk.TclError:
            request.accepted = False
        finally:
            request.event.set()

    def _show_main_page(self):
        self.settings_page.grid_remove()
        self.main_page.grid()
        self.main_page.tkraise()

    def _settings_updated(self):
        self._log("Параметры Kevin сохранены.")
        self._check_ollama()

    def _open_commands(self):
        if self._settings_window is not None and self._settings_window.winfo_exists():
            self._settings_window.focus()
            return
        try:
            self._settings_window = SettingsWindow(
                self,
                self.commands_path,
                self._commands_updated,
            )
        except (OSError, ValueError) as error:
            messagebox.showerror(
                "Kevin | Отказ системы",
                "Не удалось открыть команды:\n{}".format(error),
                parent=self,
            )

    def _commands_updated(self):
        self._log("Список локальных команд сохранён.")

    def _toggle_silence(self):
        enabled = not self.voice.silent
        self.voice.set_silent(enabled)
        self.silence_button.set_icon("speaker_muted" if enabled else "speaker")
        self.silence_button.set_tooltip(
            "Выключить тихий режим" if enabled else "Включить тихий режим"
        )
        self._set_emotion("sleep" if enabled else "neutral")
        self._set_visualizer_mode("sleep" if enabled else "idle")
        self._log("Тихий режим {}.".format("включён" if enabled else "выключен"))

    def _close(self):
        if self._voice_overlay is not None and self._voice_overlay.winfo_exists():
            self._voice_overlay.destroy()
        self.destroy()
