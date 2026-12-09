import logging
import queue
import sys
import threading
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk

from config import APP_DISPLAY_NAME, EMOTIONS, VOICE_PRESETS, ensure_commands_file, load_commands
from core.brain import Brain
from core.executor import ActionExecutor
from core.voice import VoiceManager
from ui.main_window import MainWindow
from ui.privacy_ui import request_startup_consent


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    events = queue.Queue()

    try:
        if not request_startup_consent():
            return
        commands_path = ensure_commands_file()
        commands = load_commands(commands_path)
        brain = Brain(commands_path=Path(commands_path))
    except (OSError, ValueError) as error:
        root = ctk.CTk()
        root.withdraw()
        messagebox.showerror("{} | Отказ системы".format(APP_DISPLAY_NAME), "Не удалось загрузить настройки:\n{}".format(error))
        root.destroy()
        raise

    voice = VoiceManager(
        presets=VOICE_PRESETS,
        on_error=lambda message: events.put(("log", message)),
        on_speech_state=lambda active: events.put(("speaking", active)),
        on_status=lambda message: events.put(("voice_status", message)),
    )
    voice_settings = brain.get_ollama_settings()
    voice.set_preset(voice_settings["voice_profile"])
    voice.set_rate(voice_settings["voice_rate"])
    voice.set_volume(voice_settings["voice_volume"])
    executor = ActionExecutor(voice=voice)

    app = MainWindow(
        commands_path=Path(commands_path),
        brain=brain,
        executor=executor,
        voice=voice,
        events=events,
        emotions=EMOTIONS,
        voice_presets=VOICE_PRESETS,
    )
    if "--minimized" in sys.argv[1:]:
        app.after(300, app._minimize_to_voice_overlay)
    app.mainloop()


if __name__ == "__main__":
    main()
