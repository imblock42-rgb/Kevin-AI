import customtkinter as ctk
import tkinter as tk

from config import COLORS, FONT_UI
from core.privacy import has_current_consent, load_privacy_policy, save_consent


class PrivacyPolicyWindow(ctk.CTkToplevel):
    def __init__(self, parent, require_consent=False):
        super().__init__(parent)
        self.require_consent = require_consent
        self.accepted = False
        self.title("Kevin | Политика конфиденциальности")
        self.geometry("760x700")
        self.minsize(620, 560)
        self.configure(fg_color=COLORS["background"])
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self._decline)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(
            self,
            text="ПОЛИТИКА КОНФИДЕНЦИАЛЬНОСТИ KEVIN",
            text_color=COLORS["accent_bright"],
            font=(FONT_UI, 20, "bold"),
            anchor="w",
        ).grid(row=0, column=0, padx=20, pady=(18, 8), sticky="ew")
        ctk.CTkLabel(
            self,
            text=(
                "Аудио с микрофона отправляется в Google Speech Recognition. "
                "Текстовые запросы отправляются по указанному адресу Ollama; по умолчанию "
                "это локальный компьютер. По запросу Kevin ищет имена файлов на подключённых "
                "дисках; изменения требуют подтверждения. Голос Piper загружается при "
                "первом запуске и затем синтезирует речь локально."
            ),
            text_color=COLORS["text"],
            font=(FONT_UI, 11),
            justify="left",
            anchor="w",
            wraplength=700,
        ).grid(row=1, column=0, padx=20, pady=(0, 8), sticky="ew")
        self.policy_text = ctk.CTkTextbox(
            self,
            fg_color=COLORS["panel"],
            text_color=COLORS["text"],
            border_color=COLORS["border"],
            border_width=1,
            corner_radius=6,
            font=(FONT_UI, 11),
            wrap="word",
        )
        self.policy_text.grid(row=2, column=0, padx=20, pady=8, sticky="nsew")
        self.policy_text.insert("1.0", self._display_text(load_privacy_policy()))
        self.policy_text.configure(state="disabled")

        self.accept_var = tk.BooleanVar(value=False)
        if require_consent:
            ctk.CTkCheckBox(
                self,
                text="Я ознакомился с политикой и согласен с описанной обработкой данных",
                variable=self.accept_var,
                command=self._update_accept_button,
                fg_color=COLORS["accent"],
                hover_color=COLORS["accent_bright"],
                border_color=COLORS["muted"],
                checkmark_color=COLORS["background"],
                text_color=COLORS["text"],
                font=(FONT_UI, 10),
            ).grid(row=3, column=0, padx=20, pady=(8, 4), sticky="w")
        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.grid(row=4, column=0, padx=20, pady=(6, 18), sticky="ew")
        actions.grid_columnconfigure(0, weight=1)
        if require_consent:
            ctk.CTkButton(
                actions,
                text="ОТКАЗАТЬСЯ И ВЫЙТИ",
                command=self._decline,
                fg_color=COLORS["panel"],
                hover_color=COLORS["border"],
                border_color=COLORS["border"],
                border_width=1,
                text_color=COLORS["text"],
                font=(FONT_UI, 10, "bold"),
                height=40,
            ).grid(row=0, column=0, padx=(0, 8), sticky="ew")
            self.accept_button = ctk.CTkButton(
                actions,
                text="ПРИНЯТЬ И ПРОДОЛЖИТЬ",
                command=self._accept,
                state="disabled",
                fg_color=COLORS["accent"],
                hover_color=COLORS["accent_bright"],
                text_color=COLORS["background"],
                font=(FONT_UI, 10, "bold"),
                height=40,
            )
            self.accept_button.grid(row=0, column=1, padx=(8, 0), sticky="ew")
            actions.grid_columnconfigure(0, weight=1)
            actions.grid_columnconfigure(1, weight=1)
        else:
            ctk.CTkButton(
                actions,
                text="ЗАКРЫТЬ",
                command=self.destroy,
                fg_color=COLORS["panel"],
                hover_color=COLORS["border"],
                border_color=COLORS["border"],
                border_width=1,
                text_color=COLORS["text"],
                font=(FONT_UI, 10, "bold"),
                height=40,
            ).grid(row=0, column=0, sticky="e")

        self.grab_set()
        self.focus_force()

    @staticmethod
    def _display_text(policy):
        lines = []
        for line in policy.splitlines():
            if line.startswith("#"):
                line = line.lstrip("# ").upper()
            line = line.replace("**", "").replace("`", "")
            lines.append(line)
        return "\n".join(lines)

    def _update_accept_button(self):
        self.accept_button.configure(
            state="normal" if self.accept_var.get() else "disabled"
        )

    def _accept(self):
        if not self.accept_var.get():
            return
        self.accepted = True
        self.destroy()

    def _decline(self):
        self.accepted = False
        self.destroy()


def request_startup_consent():
    if has_current_consent():
        return True
    root = ctk.CTk()
    root.withdraw()
    try:
        dialog = PrivacyPolicyWindow(root, require_consent=True)
        root.wait_window(dialog)
        accepted = dialog.accepted
        if accepted:
            save_consent()
        return accepted
    finally:
        root.destroy()


def show_privacy_policy(parent):
    return PrivacyPolicyWindow(parent)
