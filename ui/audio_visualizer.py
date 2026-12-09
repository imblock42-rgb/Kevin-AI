import math
import time
import tkinter as tk

from config import COLORS


_MODE_AMPLITUDES = {
    "idle": 0.12,
    "listening": 0.95,
    "thinking": 0.48,
    "speaking": 0.88,
    "alert": 0.62,
    "sleep": 0.035,
}


class AudioVisualizer(tk.Canvas):
    def __init__(self, parent, width=900, height=190):
        super().__init__(
            parent,
            width=width,
            height=height,
            background=COLORS["panel"],
            highlightthickness=0,
            borderwidth=0,
        )
        self._mode = "idle"
        self._amplitude = _MODE_AMPLITUDES[self._mode]
        self._target_amplitude = self._amplitude
        self._started_at = time.monotonic()
        self._bar_count = 73
        self._baseline = self.create_line(0, 0, 0, 0, fill=COLORS["border"], width=1)
        self._bars = []
        for _ in range(self._bar_count):
            glow = self.create_rectangle(0, 0, 0, 0, fill="#3F3F46", outline="")
            mid = self.create_rectangle(0, 0, 0, 0, fill=COLORS["accent"], outline="")
            core = self.create_rectangle(0, 0, 0, 0, fill=COLORS["accent_bright"], outline="")
            self._bars.append((glow, mid, core))
        self.after(35, self._animate)

    def set_mode(self, mode):
        if mode not in _MODE_AMPLITUDES:
            mode = "idle"
        self._mode = mode
        self._target_amplitude = _MODE_AMPLITUDES[mode]

    def _animate(self):
        if not self.winfo_exists():
            return
        width = max(1, self.winfo_width())
        height = max(1, self.winfo_height())
        center_y = height / 2
        span = max(1, width - 72)
        step = span / (self._bar_count - 1)
        bar_width = max(2, min(5, step * 0.48))
        max_height = max(12, min(72, height * 0.40))
        phase = (time.monotonic() - self._started_at) * 2.3
        self._amplitude += (self._target_amplitude - self._amplitude) * 0.10
        self.coords(self._baseline, 28, center_y, width - 28, center_y)

        for index, (glow, mid, core) in enumerate(self._bars):
            position = index / (self._bar_count - 1)
            envelope = 0.14 + 0.86 * math.sin(math.pi * position) ** 1.4
            carrier = (
                0.18
                + 0.48 * abs(math.sin(index * 0.43 + phase))
                + 0.26 * abs(math.sin(index * 0.17 - phase * 0.73))
            )
            bar_height = max(2, max_height * self._amplitude * envelope * carrier)
            x = 36 + index * step
            self.coords(glow, x - bar_width / 2, center_y - bar_height / 2, x + bar_width / 2, center_y + bar_height / 2)
            self.coords(mid, x - bar_width / 2, center_y - bar_height * 0.42, x + bar_width / 2, center_y + bar_height * 0.42)
            self.coords(core, x - bar_width / 2, center_y - bar_height * 0.28, x + bar_width / 2, center_y + bar_height * 0.28)
        self.after(35, self._animate)
