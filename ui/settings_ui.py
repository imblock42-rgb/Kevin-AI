import json
import os
import tempfile
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

from config import COLORS, EMOTIONS, FONT_MONO, FONT_UI, load_commands


class SettingsWindow(ctk.CTkToplevel):
    def __init__(self, parent, commands_path, on_saved):
        super().__init__(parent)
        self.commands_path = commands_path
        self.on_saved = on_saved
        self.commands = load_commands(commands_path)
        self.selected_trigger = None

        self.title("Kevin | Команды")
        self.geometry("760x560")
        self.minsize(680, 500)
        self.configure(fg_color=COLORS["background"])
        self.transient(parent)
        self.grab_set()

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.command_list = tk.Listbox(
            self,
            bg=COLORS["panel"],
            fg=COLORS["text"],
            selectbackground=COLORS["accent"],
            selectforeground=COLORS["background"],
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            relief="flat",
            font=(FONT_UI, 11),
            activestyle="none",
        )
        self.command_list.grid(row=0, column=0, rowspan=5, sticky="nsew", padx=(16, 8), pady=16)
        self.command_list.bind("<<ListboxSelect>>", self._select_command)

        editor = ctk.CTkFrame(self, fg_color=COLORS["panel"], corner_radius=4)
        editor.grid(row=0, column=1, sticky="nsew", padx=(8, 16), pady=16)
        editor.grid_columnconfigure(0, weight=1)
        editor.grid_rowconfigure(5, weight=1)

        self.trigger_entry = self._entry(editor, "Триггер команды", 0)
        self.reply_entry = self._entry(editor, "Ответ Kevin", 1)

        ctk.CTkLabel(
            editor,
            text="Эмоция",
            text_color=COLORS["muted"],
            font=(FONT_UI, 11),
            anchor="w",
        ).grid(row=2, column=0, padx=14, pady=(8, 2), sticky="ew")
        self.emotion_menu = ctk.CTkOptionMenu(
            editor,
            values=list(EMOTIONS),
            fg_color=COLORS["input"],
            button_color=COLORS["border"],
            button_hover_color=COLORS["accent"],
            text_color=COLORS["text"],
            dropdown_fg_color=COLORS["panel"],
            dropdown_text_color=COLORS["text"],
            font=(FONT_UI, 11),
        )
        self.emotion_menu.grid(row=3, column=0, padx=14, sticky="ew")

        ctk.CTkLabel(
            editor,
            text="Действие (JSON) или null",
            text_color=COLORS["muted"],
            font=(FONT_UI, 11),
            anchor="w",
        ).grid(row=4, column=0, padx=14, pady=(10, 2), sticky="ew")
        self.action_text = ctk.CTkTextbox(
            editor,
            fg_color=COLORS["input"],
            text_color=COLORS["text"],
            border_color=COLORS["border"],
            border_width=1,
            corner_radius=3,
            font=(FONT_MONO, 11),
        )
        self.action_text.grid(row=5, column=0, padx=14, pady=(0, 10), sticky="nsew")

        controls = ctk.CTkFrame(self, fg_color="transparent")
        controls.grid(row=1, column=1, sticky="ew", padx=16, pady=(0, 16))
        for index in range(3):
            controls.grid_columnconfigure(index, weight=1)
        self._button(controls, "Новая", self._new_command).grid(row=0, column=0, padx=(0, 4), sticky="ew")
        self._button(controls, "Сохранить", self._save_command).grid(row=0, column=1, padx=4, sticky="ew")
        self._button(controls, "Удалить", self._delete_command).grid(row=0, column=2, padx=(4, 0), sticky="ew")

        self._refresh_list()
        self.protocol("WM_DELETE_WINDOW", self.destroy)

    @staticmethod
    def _entry(parent, label, row):
        ctk.CTkLabel(
            parent,
            text=label,
            text_color=COLORS["muted"],
            font=(FONT_UI, 11),
            anchor="w",
        ).grid(row=row * 2, column=0, padx=14, pady=(8, 2), sticky="ew")
        entry = ctk.CTkEntry(
            parent,
            fg_color=COLORS["input"],
            text_color=COLORS["text"],
            border_color=COLORS["border"],
            font=(FONT_UI, 11),
        )
        entry.grid(row=row * 2 + 1, column=0, padx=14, sticky="ew")
        return entry

    @staticmethod
    def _button(parent, text, command):
        return ctk.CTkButton(
            parent,
            text=text,
            command=command,
            fg_color=COLORS["input"],
            hover_color=COLORS["border"],
            border_color=COLORS["accent"],
            border_width=1,
            text_color=COLORS["text"],
            corner_radius=3,
            font=(FONT_UI, 11),
        )

    def _refresh_list(self):
        self.command_list.delete(0, tk.END)
        for trigger in sorted(self.commands):
            self.command_list.insert(tk.END, trigger)

    def _select_command(self, _event=None):
        selection = self.command_list.curselection()
        if not selection:
            return
        trigger = self.command_list.get(selection[0])
        entry = self.commands[trigger]
        self.selected_trigger = trigger
        self._set_entry(self.trigger_entry, trigger)
        self._set_entry(self.reply_entry, entry["reply"])
        self.emotion_menu.set(entry.get("emotion", "neutral"))
        self.action_text.delete("1.0", tk.END)
        self.action_text.insert(
            "1.0",
            json.dumps(entry.get("action"), ensure_ascii=False, indent=2),
        )

    @staticmethod
    def _set_entry(entry, value):
        entry.delete(0, tk.END)
        entry.insert(0, value)

    def _new_command(self):
        self.selected_trigger = None
        self.command_list.selection_clear(0, tk.END)
        self._set_entry(self.trigger_entry, "")
        self._set_entry(self.reply_entry, "")
        self.emotion_menu.set("neutral")
        self.action_text.delete("1.0", tk.END)
        self.action_text.insert("1.0", "null")
        self.trigger_entry.focus_set()

    def _save_command(self):
        trigger = self.trigger_entry.get().strip()
        reply = self.reply_entry.get().strip()
        if not trigger or not reply:
            messagebox.showerror("Kevin | Команды", "Заполните триггер и ответ.", parent=self)
            return
        try:
            action = json.loads(self.action_text.get("1.0", tk.END).strip() or "null")
            if action is not None and not isinstance(action, dict):
                raise ValueError("Действие должно быть объектом JSON или null.")
        except (json.JSONDecodeError, ValueError) as error:
            messagebox.showerror("Kevin | Команды", "Некорректное действие:\n{}".format(error), parent=self)
            return

        previous_commands = dict(self.commands)
        if self.selected_trigger and trigger != self.selected_trigger:
            self.commands.pop(self.selected_trigger, None)
        self.commands[trigger] = {
            "reply": reply,
            "emotion": self.emotion_menu.get(),
            "action": action,
        }
        try:
            self._write_commands()
        except OSError as error:
            self.commands = previous_commands
            messagebox.showerror("Kevin | Команды", "Не удалось сохранить файл:\n{}".format(error), parent=self)
            return
        self.selected_trigger = trigger
        self._refresh_list()
        self.on_saved()

    def _delete_command(self):
        trigger = self.selected_trigger
        if not trigger or trigger not in self.commands:
            return
        if not messagebox.askyesno(
            "Kevin | Команды",
            "Удалить команду «{}»?".format(trigger),
            parent=self,
        ):
            return
        previous_commands = dict(self.commands)
        self.commands.pop(trigger)
        try:
            self._write_commands()
        except OSError as error:
            self.commands = previous_commands
            messagebox.showerror("Kevin | Команды", "Не удалось сохранить файл:\n{}".format(error), parent=self)
            return
        self.selected_trigger = None
        self._refresh_list()
        self._new_command()
        self.on_saved()

    def _write_commands(self):
        load_commands_from_mapping(self.commands)
        self.commands_path.parent.mkdir(parents=True, exist_ok=True)
        handle, temporary_path = tempfile.mkstemp(
            prefix="commands-",
            suffix=".tmp",
            dir=str(self.commands_path.parent),
        )
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as temporary_file:
                json.dump(self.commands, temporary_file, ensure_ascii=False, indent=2)
                temporary_file.write("\n")
            os.replace(temporary_path, self.commands_path)
        finally:
            if os.path.exists(temporary_path):
                os.unlink(temporary_path)


def load_commands_from_mapping(commands):
    if not isinstance(commands, dict):
        raise ValueError("Список команд должен быть объектом.")
    for trigger, entry in commands.items():
        if (
            not isinstance(trigger, str)
            or not trigger.strip()
            or not isinstance(entry, dict)
            or not isinstance(entry.get("reply"), str)
        ):
            raise ValueError("У команды должен быть непустой триггер и ответ.")
        if entry.get("emotion", "neutral") not in EMOTIONS:
            raise ValueError("Указана неизвестная эмоция.")
        if entry.get("action") is not None and not isinstance(entry["action"], dict):
            raise ValueError("Действие должно быть объектом или null.")
