import queue
import threading
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

from config import COLORS, FONT_UI
from ui.icon_button import IconButton


class SettingsPage(ctk.CTkFrame):
    def __init__(
        self,
        parent,
        brain,
        voice,
        voice_presets,
        on_back,
        on_saved,
        on_download_installer,
        on_install_installer,
        on_open_privacy,
        on_open_licenses,
        on_open_commands,
    ):
        super().__init__(parent, fg_color="transparent", corner_radius=0)
        self.brain = brain
        self.voice = voice
        self.voice_presets = voice_presets
        self.on_saved = on_saved
        self.on_download_installer = on_download_installer
        self.on_install_installer = on_install_installer
        self.on_open_privacy = on_open_privacy
        self.on_open_licenses = on_open_licenses
        self.on_open_commands = on_open_commands
        self.events = queue.Queue()
        self.installer_path = None
        self.settings = brain.get_ollama_settings()

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self._build_header(on_back)
        self._build_panels()
        self.after(100, self._drain_events)

    def _build_header(self, on_back):
        header = ctk.CTkFrame(self, fg_color=COLORS["panel"], corner_radius=3)
        header.grid(row=0, column=0, padx=16, pady=(12, 8), sticky="ew")
        header.grid_columnconfigure(1, weight=1)
        IconButton(header, "back", on_back, "Назад к главному экрану").grid(
            row=0, column=0, padx=(10, 4), pady=8
        )
        ctk.CTkLabel(
            header,
            text="ПАРАМЕТРЫ KEVIN",
            text_color=COLORS["accent_bright"],
            font=(FONT_UI, 18, "bold"),
            anchor="w",
        ).grid(row=0, column=1, padx=8, pady=10, sticky="w")
        ctk.CTkLabel(
            header,
            text="ЛОКАЛЬНАЯ МОДЕЛЬ  /  ЗВУК",
            text_color=COLORS["muted"],
            font=(FONT_UI, 10),
        ).grid(row=0, column=2, padx=14, pady=10, sticky="e")

    def _build_panels(self):
        body = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            scrollbar_button_color=COLORS["border"],
            scrollbar_button_hover_color=COLORS["accent"],
        )
        body.grid(row=1, column=0, padx=16, pady=(0, 14), sticky="nsew")
        for column in range(2):
            body.grid_columnconfigure(column, weight=1, uniform="settings")

        ollama = self._card(body, "ЛОКАЛЬНЫЙ ИНТЕЛЛЕКТ", 0)
        ollama.grid_columnconfigure(0, weight=1)
        self._field_label(ollama, "Адрес Ollama", 1)
        self.url_entry = self._entry(ollama, self.settings["ollama_url"], 2)
        self._field_label(ollama, "Модель", 3)
        self.model_entry = self._entry(ollama, self.settings["ollama_model"], 4)
        self.auto_model_var = tk.BooleanVar(value=self.settings["auto_download_model"])
        self.auto_model_check = self._checkbox(
            ollama,
            "Загружать модель при первом запуске",
            self.auto_model_var,
            5,
        )
        self.auto_ollama_var = tk.BooleanVar(
            value=self.settings["auto_download_ollama_installer"]
        )
        self.auto_ollama_check = self._checkbox(
            ollama,
            "Скачивать установщик Ollama, если она не найдена",
            self.auto_ollama_var,
            6,
        )

        actions = ctk.CTkFrame(ollama, fg_color="transparent")
        actions.grid(row=7, column=0, padx=14, pady=(10, 4), sticky="ew")
        for column in range(2):
            actions.grid_columnconfigure(column, weight=1)
        self.save_button = self._button(actions, "СОХРАНИТЬ", self._save)
        self.save_button.grid(row=0, column=0, padx=(0, 4), sticky="ew")
        self.test_button = self._button(actions, "ПРОВЕРИТЬ", self._test_connection)
        self.test_button.grid(row=0, column=1, padx=(4, 0), sticky="ew")
        self.pull_button = self._button(actions, "ЗАГРУЗИТЬ МОДЕЛЬ", self._pull_model)
        self.pull_button.grid(row=1, column=0, padx=(0, 4), pady=(8, 0), sticky="ew")
        self.download_installer_button = self._button(
            actions,
            "СКАЧАТЬ OLLAMA",
            self.on_download_installer,
        )
        self.download_installer_button.grid(
            row=1, column=1, padx=(4, 0), pady=(8, 0), sticky="ew"
        )
        self.install_button = self._button(
            actions,
            "ЗАПУСТИТЬ УСТАНОВЩИК",
            self.on_install_installer,
            state="disabled",
        )
        self.install_button.grid(row=2, column=0, columnspan=2, pady=(8, 0), sticky="ew")

        self.progress = ctk.CTkProgressBar(
            ollama,
            fg_color=COLORS["border"],
            progress_color=COLORS["accent"],
            height=8,
        )
        self.progress.set(0)
        self.progress.grid(row=8, column=0, padx=14, pady=(12, 4), sticky="ew")
        self.ollama_status = ctk.CTkLabel(
            ollama,
            text="Проверяю локальную службу...",
            text_color=COLORS["muted"],
            font=(FONT_UI, 10),
            anchor="w",
            justify="left",
            wraplength=420,
        )
        self.ollama_status.grid(row=9, column=0, padx=14, pady=(4, 14), sticky="ew")

        audio = self._card(body, "ГОЛОС И МИКРОФОН", 1)
        audio.grid_columnconfigure(0, weight=1)
        self._field_label(audio, "Голосовой профиль", 1)
        self.voice_menu = ctk.CTkOptionMenu(
            audio,
            values=list(self.voice_presets),
            fg_color=COLORS["input"],
            button_color=COLORS["border"],
            button_hover_color=COLORS["muted"],
            text_color=COLORS["text"],
            dropdown_fg_color=COLORS["panel"],
            dropdown_text_color=COLORS["text"],
            font=(FONT_UI, 11),
            height=36,
        )
        self.voice_menu.set(self.settings["voice_profile"])
        self.voice_menu.grid(row=2, column=0, padx=14, pady=(0, 6), sticky="ew")

        self.rate_label = self._slider_label(audio, "Темп речи", self.settings["voice_rate"], 3)
        self.rate_slider = ctk.CTkSlider(
            audio,
            from_=80,
            to=260,
            number_of_steps=180,
            command=self._rate_changed,
            fg_color=COLORS["border"],
            progress_color=COLORS["accent"],
            button_color=COLORS["accent_bright"],
            button_hover_color=COLORS["text"],
        )
        self.rate_slider.set(self.settings["voice_rate"])
        self.rate_slider.grid(row=4, column=0, padx=14, pady=(4, 10), sticky="ew")

        volume_percent = int(round(self.settings["voice_volume"] * 100))
        self.volume_label = self._slider_label(audio, "Громкость", volume_percent, 5)
        self.volume_slider = ctk.CTkSlider(
            audio,
            from_=0,
            to=100,
            number_of_steps=100,
            command=self._volume_changed,
            fg_color=COLORS["border"],
            progress_color=COLORS["accent"],
            button_color=COLORS["accent_bright"],
            button_hover_color=COLORS["text"],
        )
        self.volume_slider.set(volume_percent)
        self.volume_slider.grid(row=6, column=0, padx=14, pady=(4, 10), sticky="ew")

        self._button(audio, "ПРОВЕРИТЬ ОЗВУЧКУ", self._test_voice).grid(
            row=7, column=0, padx=14, pady=(6, 8), sticky="ew"
        )
        self.voice_status = ctk.CTkLabel(
            audio,
            text="Piper: готовлю локальный русский голос (первая загрузка — около 63 МБ).",
            text_color=COLORS["muted"],
            font=(FONT_UI, 10),
            anchor="w",
            justify="left",
            wraplength=420,
        )
        self.voice_status.grid(row=8, column=0, padx=14, pady=(8, 4), sticky="ew")
        ctk.CTkLabel(
            audio,
            text="Распознавание речи использует Google и требует интернет.",
            text_color=COLORS["muted"],
            font=(FONT_UI, 10),
            anchor="w",
            justify="left",
            wraplength=420,
        ).grid(row=9, column=0, padx=14, pady=(2, 8), sticky="ew")
        self._button(
            audio,
            "ПОЛИТИКА КОНФИДЕНЦИАЛЬНОСТИ",
            self.on_open_privacy,
        ).grid(row=10, column=0, padx=14, pady=(4, 6), sticky="ew")
        self._button(
            audio,
            "ЛИЦЕНЗИИ И ОТКРЫТЫЙ КОД",
            self.on_open_licenses,
        ).grid(row=11, column=0, padx=14, pady=(4, 14), sticky="ew")
        self.autostart_var = tk.BooleanVar(
            value=self.settings["launch_at_startup"]
        )
        self._checkbox(
            audio,
            "Запускать Kevin вместе с Windows (свернутым)",
            self.autostart_var,
            12,
        )
        self._button(
            audio,
            "УПРАВЛЕНИЕ ЛОКАЛЬНЫМИ КОМАНДАМИ",
            self.on_open_commands,
        ).grid(row=13, column=0, padx=14, pady=(8, 14), sticky="ew")

    @staticmethod
    def _card(parent, title, column):
        card = ctk.CTkFrame(
            parent,
            fg_color=COLORS["panel"],
            border_color=COLORS["border"],
            border_width=1,
            corner_radius=3,
        )
        card.grid(row=0, column=column, padx=(0, 6) if column == 0 else (6, 0), pady=4, sticky="nsew")
        ctk.CTkLabel(
            card,
            text=title,
            text_color=COLORS["accent_bright"],
            font=(FONT_UI, 13, "bold"),
            anchor="w",
        ).grid(row=0, column=0, padx=14, pady=(14, 8), sticky="ew")
        return card

    @staticmethod
    def _field_label(parent, text, row):
        ctk.CTkLabel(
            parent,
            text=text,
            text_color=COLORS["muted"],
            font=(FONT_UI, 10),
            anchor="w",
        ).grid(row=row, column=0, padx=14, pady=(8, 3), sticky="ew")

    @staticmethod
    def _entry(parent, value, row):
        entry = ctk.CTkEntry(
            parent,
            fg_color=COLORS["input"],
            text_color=COLORS["text"],
            border_color=COLORS["border"],
            font=(FONT_UI, 11),
            height=36,
        )
        entry.insert(0, value)
        entry.grid(row=row, column=0, padx=14, pady=(0, 4), sticky="ew")
        return entry

    @staticmethod
    def _checkbox(parent, text, variable, row):
        checkbox = ctk.CTkCheckBox(
            parent,
            text=text,
            variable=variable,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_bright"],
            border_color=COLORS["muted"],
            checkmark_color=COLORS["background"],
            text_color=COLORS["text"],
            font=(FONT_UI, 10),
            checkbox_width=18,
            checkbox_height=18,
        )
        checkbox.grid(row=row, column=0, padx=14, pady=(9, 2), sticky="w")
        return checkbox

    @staticmethod
    def _slider_label(parent, title, value, row):
        label = ctk.CTkLabel(
            parent,
            text="{}  {}".format(title, value),
            text_color=COLORS["muted"],
            font=(FONT_UI, 10),
            anchor="w",
        )
        label.grid(row=row, column=0, padx=14, pady=(10, 0), sticky="ew")
        return label

    @staticmethod
    def _button(parent, text, command, state="normal"):
        return ctk.CTkButton(
            parent,
            text=text,
            command=command,
            state=state,
            fg_color=COLORS["input"],
            hover_color=COLORS["border"],
            border_color=COLORS["accent"],
            border_width=1,
            text_color=COLORS["text"],
            text_color_disabled=COLORS["muted"],
            corner_radius=3,
            font=(FONT_UI, 10),
            height=36,
        )

    def _save_current(self):
        settings = self.brain.get_ollama_settings()
        self.brain.configure_ollama(
            self.url_entry.get().strip(),
            self.model_entry.get().strip(),
            auto_download_model=self.auto_model_var.get(),
            auto_download_ollama_installer=self.auto_ollama_var.get(),
        )
        self.brain.configure_voice(
            self.voice_menu.get(),
            int(round(self.rate_slider.get())),
            round(self.volume_slider.get() / 100, 2),
        )
        self.brain.configure_startup(self.autostart_var.get())
        self.settings = self.brain.get_ollama_settings()
        self.voice.set_preset(self.settings["voice_profile"])
        self.voice.set_rate(self.settings["voice_rate"])
        self.voice.set_volume(self.settings["voice_volume"])
        if settings["ollama_url"] != self.settings["ollama_url"] or settings["ollama_model"] != self.settings["ollama_model"]:
            self.progress.set(0)

    def _save(self):
        try:
            self._save_current()
        except (OSError, ValueError) as error:
            messagebox.showerror(
                "Kevin | Параметры",
                "Не удалось сохранить настройки:\n{}".format(error),
                parent=self,
            )
            return
        self.ollama_status.configure(text="Параметры сохранены, сэр.")
        self.on_saved()

    def _test_connection(self):
        if not self._save_before_operation():
            return
        settings = self.brain.get_ollama_settings()
        self._start_operation("Проверяю локальную службу...")
        threading.Thread(
            target=self._test_worker,
            args=(settings["ollama_url"], settings["ollama_model"]),
            name="K9-Ollama-Test",
            daemon=True,
        ).start()

    def _test_worker(self, ollama_url, model):
        try:
            result = self.brain.test_connection(ollama_url, model)
            self.events.put(("tested", result))
        except (OSError, RuntimeError, ValueError) as error:
            self.events.put(("failure", str(error)))

    def _pull_model(self):
        if not self._save_before_operation():
            return
        settings = self.brain.get_ollama_settings()
        self._start_operation("Подключаюсь к Ollama...")
        threading.Thread(
            target=self._pull_worker,
            args=(settings["ollama_url"], settings["ollama_model"]),
            name="K9-Ollama-Pull",
            daemon=True,
        ).start()

    def _pull_worker(self, ollama_url, model):
        try:
            result = self.brain.pull_ollama_model(
                ollama_url,
                model,
                lambda status, percentage: self.events.put(("progress", (status, percentage))),
            )
            self.events.put(("complete", result))
        except (OSError, RuntimeError, ValueError) as error:
            self.events.put(("failure", str(error)))

    def _save_before_operation(self):
        try:
            self._save_current()
        except (OSError, ValueError) as error:
            messagebox.showerror(
                "Kevin | Параметры",
                "Проверьте введённые параметры:\n{}".format(error),
                parent=self,
            )
            return False
        return True

    def _test_voice(self):
        try:
            self._save_current()
        except (OSError, ValueError) as error:
            messagebox.showerror(
                "Kevin | Голос",
                "Не удалось применить настройки голоса:\n{}".format(error),
                parent=self,
            )
            return
        self.voice.speak("Проверка голосового канала. На связи, сэр.")

    def _rate_changed(self, value):
        self.rate_label.configure(text="Темп речи  {}".format(int(round(value))))
        self.voice.set_rate(int(round(value)))

    def _volume_changed(self, value):
        percent = int(round(value))
        self.volume_label.configure(text="Громкость  {}".format(percent))
        self.voice.set_volume(percent / 100)

    def _start_operation(self, message):
        self.ollama_status.configure(text=message)
        self.progress.set(0)
        for button in (self.save_button, self.test_button, self.pull_button):
            button.configure(state="disabled")

    def _drain_events(self):
        while True:
            try:
                event, payload = self.events.get_nowait()
            except queue.Empty:
                break
            if event == "progress":
                status, percentage = payload
                self.ollama_status.configure(text=status)
                if percentage is not None:
                    self.progress.set(percentage)
            elif event == "complete":
                self.progress.set(1)
                self._finish_operation(payload)
                self.on_saved()
            elif event == "tested":
                self._finish_operation(payload)
                self.on_saved()
            elif event == "failure":
                self._finish_operation("[ ! _ ! ] {}".format(payload))
            elif event == "installer_progress":
                status, percentage = payload
                self.ollama_status.configure(text=status)
                if percentage is not None:
                    self.progress.set(percentage)
            elif event == "installer_ready":
                self.set_installer_path(payload)
                self._finish_operation("Установщик готов. Запуск доступен по кнопке ниже.")
            elif event == "installer_failure":
                self._finish_operation("Не удалось скачать Ollama: {}".format(payload))
        self.after(100, self._drain_events)

    def _finish_operation(self, message):
        self.ollama_status.configure(text=message)
        for button in (self.save_button, self.test_button, self.pull_button):
            button.configure(state="normal")

    def set_ollama_status(self, message, percentage=None):
        self.ollama_status.configure(text=message)
        if percentage is not None:
            self.progress.set(percentage)

    def set_installer_path(self, installer_path):
        self.installer_path = installer_path
        self.install_button.configure(state="normal")

    def set_voice_status(self, message):
        self.voice_status.configure(text=message)
