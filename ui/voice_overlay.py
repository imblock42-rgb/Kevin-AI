import tkinter as tk

import customtkinter as ctk

from config import COLORS, FONT_UI
from ui.icon_button import IconButton


class VoiceOverlay(ctk.CTkToplevel):
    def __init__(self, parent, on_submit, on_listen, on_restore):
        super().__init__(parent)
        self.on_submit = on_submit
        self.on_listen = on_listen
        self.on_restore = on_restore
        self.title("Kevin | Голосовой режим")
        self.geometry("460x190+18+48")
        self.minsize(420, 180)
        self.attributes("-topmost", True)
        self.configure(fg_color=COLORS["background"])
        self.protocol("WM_DELETE_WINDOW", on_restore)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self, fg_color=COLORS["panel"], corner_radius=3)
        header.grid(row=0, column=0, padx=10, pady=(10, 5), sticky="ew")
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header,
            text="KEVIN  //  ГОЛОСОВОЙ РЕЖИМ",
            text_color=COLORS["accent_bright"],
            font=(FONT_UI, 11, "bold"),
            anchor="w",
        ).grid(row=0, column=0, padx=10, pady=8, sticky="ew")
        ctk.CTkButton(
            header,
            text="ПОЛНОЕ ОКНО",
            command=on_restore,
            width=122,
            height=30,
            fg_color=COLORS["input"],
            hover_color=COLORS["border"],
            border_color=COLORS["accent"],
            border_width=1,
            text_color=COLORS["text"],
            font=(FONT_UI, 9),
        ).grid(row=0, column=1, padx=8, pady=5)

        controls = ctk.CTkFrame(self, fg_color=COLORS["panel"], corner_radius=3)
        controls.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="nsew")
        controls.grid_columnconfigure(0, weight=1)
        controls.grid_rowconfigure(0, weight=1)
        self.last_message = ctk.CTkLabel(
            controls,
            text="Голосовой канал готов. Говорите или введите вопрос.",
            text_color=COLORS["muted"],
            font=(FONT_UI, 10),
            anchor="w",
            justify="left",
            wraplength=420,
        )
        self.last_message.grid(
            row=0, column=0, columnspan=3, padx=12, pady=(10, 5), sticky="ew"
        )
        self.input = ctk.CTkEntry(
            controls,
            placeholder_text="Спросите Kevin...",
            fg_color=COLORS["input"],
            text_color=COLORS["text"],
            placeholder_text_color=COLORS["muted"],
            border_color=COLORS["border"],
            font=(FONT_UI, 11),
            height=38,
        )
        self.input.grid(row=1, column=0, padx=(10, 4), pady=(2, 10), sticky="ew")
        self.input.bind("<Return>", self._submit_text)
        IconButton(controls, "mic", on_listen, "Голосовой ввод", size=38).grid(
            row=1, column=1, padx=4, pady=(2, 10)
        )
        IconButton(controls, "send", self._submit_text, "Отправить", size=38).grid(
            row=1, column=2, padx=(4, 10), pady=(2, 10)
        )
        self.grab_release()
        self.lift()

    def _submit_text(self, _event=None):
        text = self.input.get().strip()
        if text:
            self.input.delete(0, tk.END)
            self.on_submit(text)
        return "break"

    def set_status(self, text):
        if self.winfo_exists():
            self.last_message.configure(text=text)

    def set_listening(self, listening):
        if not self.winfo_exists():
            return
        self.last_message.configure(
            text="Слушаю вас..." if listening else "Голосовой канал готов."
        )
