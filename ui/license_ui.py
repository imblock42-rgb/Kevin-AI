import customtkinter as ctk

from config import COLORS, FONT_MONO, FONT_UI, get_resource_path


class LicenseNoticesWindow(ctk.CTkToplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Kevin | Лицензии и открытый код")
        self.geometry("780x700")
        self.minsize(620, 520)
        self.configure(fg_color=COLORS["background"])
        self.transient(parent)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            self,
            text="ЛИЦЕНЗИИ И ОТКРЫТЫЙ КОД",
            text_color=COLORS["accent_bright"],
            font=(FONT_UI, 18, "bold"),
            anchor="w",
        ).grid(row=0, column=0, padx=18, pady=(16, 8), sticky="ew")

        notices = ctk.CTkTextbox(
            self,
            fg_color=COLORS["panel"],
            text_color=COLORS["text"],
            border_color=COLORS["border"],
            border_width=1,
            corner_radius=3,
            font=(FONT_MONO, 10),
            wrap="word",
        )
        notices.grid(row=1, column=0, padx=18, pady=8, sticky="nsew")
        extra_licenses = []
        for license_path in sorted(get_resource_path("licenses").glob("*.txt")):
            extra_licenses.append(
                "\n\n==================== {} ====================\n\n{}".format(
                    license_path.name,
                    license_path.read_text(encoding="utf-8"),
                )
            )
        content = (
                "Kevin распространяется по GNU GPL версии 3 или, по вашему выбору, "
                "любой более поздней версии.\n"
                "Copyright (C) 2026 Kevin contributors.\n"
                "Программа предоставляется БЕЗ КАКИХ-ЛИБО ГАРАНТИЙ.\n"
                "Вы вправе распространять и изменять программу на условиях GNU GPL.\n\n"
            "==================== GNU GENERAL PUBLIC LICENSE ====================\n\n"
            + get_resource_path("LICENSE").read_text(encoding="utf-8")
            + "\n\n==================== THIRD-PARTY NOTICES ====================\n\n"
            + get_resource_path("THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
            + "".join(extra_licenses)
        )
        notices.insert("1.0", content)
        notices.configure(state="disabled")

        ctk.CTkButton(
            self,
            text="ЗАКРЫТЬ",
            command=self.destroy,
            fg_color=COLORS["panel"],
            hover_color=COLORS["border"],
            border_color=COLORS["border"],
            border_width=1,
            text_color=COLORS["text"],
            font=(FONT_UI, 10, "bold"),
            height=38,
        ).grid(row=2, column=0, padx=18, pady=(6, 16), sticky="e")
        self.grab_set()
        self.focus_force()
