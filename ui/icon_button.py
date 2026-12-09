import math
import tkinter as tk

from config import COLORS, FONT_UI


class IconButton(tk.Canvas):
    def __init__(self, parent, icon, command, tooltip, size=42):
        super().__init__(
            parent,
            width=size,
            height=size,
            background=COLORS["panel"],
            highlightthickness=0,
            borderwidth=0,
            cursor="hand2",
        )
        self.icon = icon
        self.command = command
        self.tooltip = tooltip
        self.size = size
        self._tooltip_window = None
        self._tooltip_after_id = None
        self._draw()
        self.bind("<Button-1>", self._invoke)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def _draw(self):
        center = self.size / 2
        color = COLORS["accent_bright"]
        width = 2
        if self.icon == "gear":
            for index in range(8):
                angle = math.tau * index / 8
                self.create_line(
                    center + math.cos(angle) * 10,
                    center + math.sin(angle) * 10,
                    center + math.cos(angle) * 16,
                    center + math.sin(angle) * 16,
                    fill=color,
                    width=width,
                    capstyle=tk.ROUND,
                )
            self.create_oval(center - 12, center - 12, center + 12, center + 12, outline=color, width=width)
            self.create_oval(center - 4, center - 4, center + 4, center + 4, outline=color, width=width)
        elif self.icon in {"mic", "mic_active"}:
            self.create_oval(
                center - 5,
                center - 14,
                center + 5,
                center + 7,
                fill=color,
                outline=color,
                width=1,
            )
            self.create_rectangle(
                center - 5,
                center - 2,
                center + 5,
                center + 5,
                fill=color,
                outline=color,
            )
            self.create_line(
                center - 11,
                center - 2,
                center - 11,
                center + 4,
                center - 8,
                center + 10,
                center,
                center + 13,
                center + 8,
                center + 10,
                center + 11,
                center + 4,
                center + 11,
                center - 2,
                fill=color,
                width=width,
                smooth=True,
                capstyle=tk.ROUND,
            )
            self.create_line(center, center + 13, center, center + 19, fill=color, width=width)
            self.create_line(center - 7, center + 19, center + 7, center + 19, fill=color, width=width)
            if self.icon == "mic_active":
                self.create_line(center - 17, center - 3, center - 17, center + 5, fill=color, width=width)
                self.create_line(center + 17, center - 3, center + 17, center + 5, fill=color, width=width)
        elif self.icon == "send":
            self.create_line(
                center - 14,
                center + 1,
                center + 14,
                center - 12,
                center + 7,
                center + 14,
                center + 2,
                center + 4,
                center - 14,
                center + 1,
                fill=color,
                width=width,
                joinstyle=tk.ROUND,
            )
            self.create_line(center + 2, center + 4, center + 5, center - 4, fill=color, width=width)
        elif self.icon == "back":
            self.create_line(
                center + 13,
                center,
                center - 12,
                center,
                center - 4,
                center - 8,
                fill=color,
                width=width,
                capstyle=tk.ROUND,
                joinstyle=tk.ROUND,
            )
            self.create_line(center - 12, center, center - 4, center + 8, fill=color, width=width)
        elif self.icon == "minimize":
            self.create_line(
                center - 13,
                center,
                center + 13,
                center,
                fill=color,
                width=width + 1,
                capstyle=tk.ROUND,
            )
        elif self.icon == "list":
            for row in (-9, 0, 9):
                self.create_oval(center - 13, center + row - 1, center - 11, center + row + 1, fill=color, outline="")
                self.create_line(center - 6, center + row, center + 13, center + row, fill=color, width=width)
        elif self.icon == "speaker":
            self.create_polygon(
                center - 14,
                center - 5,
                center - 7,
                center - 5,
                center + 1,
                center - 12,
                center + 1,
                center + 12,
                center - 7,
                center + 5,
                center - 14,
                center + 5,
                outline=color,
                fill="",
                width=width,
            )
            self.create_arc(
                center - 5,
                center - 13,
                center + 16,
                center + 13,
                start=-60,
                extent=120,
                style=tk.ARC,
                outline=color,
                width=width,
            )
        elif self.icon == "speaker_muted":
            self.create_polygon(
                center - 14,
                center - 5,
                center - 7,
                center - 5,
                center + 1,
                center - 12,
                center + 1,
                center + 12,
                center - 7,
                center + 5,
                center - 14,
                center + 5,
                outline=color,
                fill="",
                width=width,
            )
            self.create_line(
                center + 5,
                center - 7,
                center + 16,
                center + 7,
                fill=color,
                width=width,
            )
            self.create_line(
                center + 16,
                center - 7,
                center + 5,
                center + 7,
                fill=color,
                width=width,
            )
        elif self.icon == "download":
            self.create_line(center, center - 13, center, center + 7, fill=color, width=width, arrow=tk.LAST)
            self.create_line(center - 12, center + 10, center - 12, center + 15, fill=color, width=width)
            self.create_line(center - 12, center + 15, center + 12, center + 15, fill=color, width=width)
            self.create_line(center + 12, center + 15, center + 12, center + 10, fill=color, width=width)
        elif self.icon == "wave":
            self.create_line(
                center - 14,
                center,
                center - 10,
                center - 4,
                center - 6,
                center + 8,
                center - 2,
                center - 10,
                center + 2,
                center + 10,
                center + 6,
                center - 7,
                center + 10,
                center + 4,
                center + 14,
                center,
                fill=color,
                width=width,
                smooth=True,
                capstyle=tk.ROUND,
                joinstyle=tk.ROUND,
            )

    def _invoke(self, _event=None):
        if self.command:
            self.command()

    def set_icon(self, icon):
        if icon != self.icon:
            self.icon = icon
            self.delete("all")
            self._draw()

    def set_tooltip(self, tooltip):
        self.tooltip = tooltip

    def _on_enter(self, _event=None):
        self.configure(background=COLORS["input"])
        if self.tooltip:
            self._tooltip_after_id = self.after(500, self._show_tooltip)

    def _on_leave(self, _event=None):
        self.configure(background=COLORS["panel"])
        if self._tooltip_after_id:
            self.after_cancel(self._tooltip_after_id)
            self._tooltip_after_id = None
        self._hide_tooltip()

    def _show_tooltip(self):
        self._tooltip_after_id = None
        if not self.winfo_exists():
            return
        popup = tk.Toplevel(self)
        popup.overrideredirect(True)
        popup.configure(background=COLORS["border"])
        label = tk.Label(
            popup,
            text=self.tooltip,
            background=COLORS["panel"],
            foreground=COLORS["text"],
            font=(FONT_UI, 10),
            padx=8,
            pady=5,
        )
        label.pack(padx=1, pady=1)
        popup.geometry("+{}+{}".format(self.winfo_rootx(), self.winfo_rooty() + self.size + 3))
        self._tooltip_window = popup

    def _hide_tooltip(self):
        if isinstance(self._tooltip_window, tk.Toplevel):
            self._tooltip_window.destroy()
        self._tooltip_window = None
