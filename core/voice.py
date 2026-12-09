import hashlib
import io
import os
import queue
import re
import shutil
import threading
import time
import urllib.error
import urllib.request
import wave
from collections import deque
from pathlib import Path

import numpy as np
import sounddevice as sd
import speech_recognition as sr

from config import get_resource_path, get_user_data_dir


PIPER_MODEL_COMMIT = "cf910fb59f1d79ab3b625a63993a108751c6c25d"
PIPER_CONFIG_COMMIT = "0ca208afc2a2ee102b1e961e72e0a7e4907be3d0"
PIPER_VOICE = "ru_RU-denis-medium"
PIPER_MODEL_SIZE = 63221984
PIPER_ASSETS = (
    (
        "ru_RU-denis-medium.onnx",
        PIPER_MODEL_COMMIT,
        "ru/ru_RU/denis/medium/ru_RU-denis-medium.onnx",
        PIPER_MODEL_SIZE,
        "879bc365cb14d1380e3f5ed6044162ccf54c99f6161871569b7f830aec3ce841",
    ),
    (
        "ru_RU-denis-medium.onnx.json",
        PIPER_CONFIG_COMMIT,
        "ru/ru_RU/denis/medium/ru_RU-denis-medium.onnx.json",
        6196,
        "5891b94580ae739a8cdc5d17591db6800333f85164d13599aca893883d99b9eb",
    ),
    (
        "MODEL_CARD",
        PIPER_MODEL_COMMIT,
        "ru/ru_RU/denis/medium/MODEL_CARD",
        418,
        "917110d5056810771fd3daea2644bbadf1341816b7631f2043b33be245903432",
    ),
)
PIPER_DOWNLOAD_ROOT = "https://huggingface.co/rhasspy/piper-voices/resolve"
SPEECH_NAME_REPLACEMENTS = (
    (r"War\s+Thunder", "Вар Тандер"),
    (r"Google\s+Chrome", "Гугл Хром"),
    (r"Visual\s+Studio\s+Code", "Вижуал Студио Код"),
    (r"Microsoft\s+Teams", "Майкрософт Тимс"),
    (r"Discord", "Дискорд"),
    (r"Telegram", "Телеграм"),
    (r"Zoom", "Зум"),
    (r"YouTube", "Ютуб"),
    (r"Spotify", "Спотифай"),
    (r"Steam", "Стим"),
    (r"Ollama", "Оллама"),
    (r"Qwen\s*3\.5(?::\s*4b)?", "Квэн три точка пять"),
    (r"Qwen", "Квэн"),
)


class VoiceInputError(RuntimeError):
    """A user-facing microphone or speech-recognition failure."""


class VoiceManager:
    def __init__(
        self,
        presets,
        on_error=None,
        on_speech_state=None,
        on_status=None,
        model_dir=None,
        sample_rate=16000,
        record_seconds=8,
    ):
        self.presets = presets
        self.on_error = on_error or (lambda message: None)
        self.on_speech_state = on_speech_state or (lambda active: None)
        self.on_status = on_status or (lambda message: None)
        self.sample_rate = sample_rate
        self.record_seconds = record_seconds
        self.model_dir = Path(model_dir) if model_dir else get_user_data_dir() / "voices"
        self._preset_name = next(iter(presets))
        self._silent = False
        self._rate = None
        self._volume = None
        self._lock = threading.Lock()
        self._speech_queue = queue.Queue()
        self._worker = threading.Thread(target=self._speech_worker, name="Kevin-TTS", daemon=True)
        self._worker.start()

    @property
    def silent(self):
        with self._lock:
            return self._silent

    def set_silent(self, enabled):
        with self._lock:
            self._silent = enabled

    def set_preset(self, preset_name):
        if preset_name not in self.presets:
            raise ValueError("Неизвестный голосовой пресет: {}".format(preset_name))
        with self._lock:
            self._preset_name = preset_name

    def set_rate(self, rate):
        if isinstance(rate, bool) or not isinstance(rate, int) or not 80 <= rate <= 260:
            raise ValueError("Скорость речи должна быть целым числом от 80 до 260.")
        with self._lock:
            self._rate = rate

    def set_volume(self, volume):
        if isinstance(volume, bool) or not isinstance(volume, (int, float)) or not 0 <= volume <= 1:
            raise ValueError("Громкость речи должна быть числом от 0 до 1.")
        with self._lock:
            self._volume = float(volume)

    def listen(self, stop_event=None):
        block_size = 1024
        threshold = 250
        silence_seconds = 0
        speech_started = False
        chunks = []
        pre_roll = deque(maxlen=5)
        started_at = time.monotonic()
        try:
            with sd.InputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype="int16",
                blocksize=block_size,
            ) as stream:
                while time.monotonic() - started_at < self.record_seconds:
                    if stop_event and stop_event.is_set():
                        break
                    samples, _overflowed = stream.read(block_size)
                    chunk = np.asarray(samples, dtype=np.int16).reshape(-1)
                    level = float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2)))
                    if not speech_started:
                        pre_roll.append(chunk.copy())
                        if level >= threshold:
                            speech_started = True
                            chunks.extend(pre_roll)
                    else:
                        chunks.append(chunk.copy())
                        if level < threshold * 0.65:
                            silence_seconds += len(chunk) / self.sample_rate
                            if silence_seconds >= 1.0:
                                break
                        else:
                            silence_seconds = 0
        except sd.PortAudioError as error:
            raise VoiceInputError("Проверьте подключение и разрешение микрофона.") from error
        if not speech_started or not chunks:
            raise VoiceInputError("Речь не обнаружена. Скажите команду и повторите запись.")
        audio_data = np.concatenate(chunks).astype(np.int16, copy=False).tobytes()
        audio = sr.AudioData(audio_data, self.sample_rate, 2)
        recognizer = sr.Recognizer()
        try:
            return recognizer.recognize_google(audio, language="ru-RU")
        except sr.UnknownValueError as error:
            raise VoiceInputError("Не удалось разобрать речь.") from error
        except sr.RequestError as error:
            raise VoiceInputError("Сервис распознавания недоступен: {}".format(error)) from error

    def speak(self, text):
        if not isinstance(text, str) or not text.strip():
            return
        text = self._prepare_speech_text(text)
        if not text:
            return
        with self._lock:
            if self._silent:
                return
        self._speech_queue.put(text)

    @staticmethod
    def _prepare_speech_text(text):
        for pattern, spoken_name in SPEECH_NAME_REPLACEMENTS:
            text = re.sub(
                r"(?<![A-Za-z0-9]){}(?![A-Za-z0-9])".format(pattern),
                spoken_name,
                text,
                flags=re.IGNORECASE,
            )
        return text.strip()

    def _speech_worker(self):
        try:
            voice = self._load_piper_voice()
        except (ImportError, OSError, RuntimeError, TimeoutError, ValueError, urllib.error.URLError) as error:
            self.on_error(
                "Piper недоступен; переключаюсь на голос Windows: {}".format(error)
            )
            self.on_status("Piper недоступен. Используется резервный голос Windows.")
            self._windows_speech_worker()
            return

        self.on_status("Локальный голос Piper готов: {}.".format(PIPER_VOICE))
        self._piper_speech_worker(voice)

    def _load_piper_voice(self):
        from piper_tts import PiperVoice

        self.model_dir.mkdir(parents=True, exist_ok=True)
        model_path = self.model_dir / PIPER_ASSETS[0][0]
        for filename, revision, relative_path, expected_size, expected_hash in PIPER_ASSETS:
            destination = self.model_dir / filename
            if self._asset_matches(destination, expected_size, expected_hash):
                continue
            bundled_asset = get_resource_path(Path("assets") / "voices" / filename)
            if bundled_asset.is_file():
                if not self._asset_matches(
                    bundled_asset, expected_size, expected_hash
                ):
                    raise ValueError(
                        "Проверка встроенного голосового файла {} не пройдена.".format(
                            filename
                        )
                    )
                temporary_path = destination.with_name(destination.name + ".install")
                try:
                    shutil.copyfile(bundled_asset, temporary_path)
                    os.replace(temporary_path, destination)
                finally:
                    if temporary_path.exists():
                        temporary_path.unlink()
                continue
            self.on_status("Загружаю локальный голос Piper: {}.".format(filename))
            self._download_asset(
                destination,
                revision,
                relative_path,
                expected_size,
                expected_hash,
                filename,
            )
        return PiperVoice.load(model_path)

    @staticmethod
    def _asset_matches(path, expected_size, expected_hash):
        if not path.is_file() or path.stat().st_size != expected_size:
            return False
        digest = hashlib.sha256()
        with path.open("rb") as asset:
            for chunk in iter(lambda: asset.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest() == expected_hash

    def _download_asset(self, destination, revision, relative_path, expected_size, expected_hash, label):
        url = "{}/{}/{}".format(PIPER_DOWNLOAD_ROOT, revision, relative_path)
        temporary_path = destination.with_name(destination.name + ".download")
        digest = hashlib.sha256()
        downloaded = 0
        last_reported_progress = -1
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "Kevin-personal-assistant"},
        )
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                with temporary_path.open("wb") as asset:
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        downloaded += len(chunk)
                        if downloaded > expected_size:
                            raise ValueError(
                                "Загруженный файл {} больше ожидаемого размера.".format(label)
                            )
                        asset.write(chunk)
                        digest.update(chunk)
                        progress = int(downloaded * 100 / expected_size)
                        if progress // 10 > last_reported_progress:
                            last_reported_progress = progress // 10
                            self.on_status(
                                "Загружаю голос Piper: {} — {}%.".format(label, progress)
                            )
            if downloaded != expected_size or digest.hexdigest() != expected_hash:
                raise ValueError(
                    "Проверка целостности файла {} не пройдена.".format(label)
                )
            os.replace(temporary_path, destination)
        finally:
            if temporary_path.exists():
                temporary_path.unlink()

    def _piper_speech_worker(self, voice):
        from piper_tts import SynthesisConfig

        while True:
            text = self._speech_queue.get()
            with self._lock:
                silent = self._silent
                preset = dict(self.presets[self._preset_name])
                rate = self._rate if self._rate is not None else preset["rate"]
                volume = self._volume if self._volume is not None else preset["volume"]
            if silent:
                continue

            self.on_speech_state(True)
            try:
                audio_file = io.BytesIO()
                synthesis = SynthesisConfig(
                    length_scale=150.0 / rate,
                    volume=volume,
                    sentence_silence=0.15,
                )
                with wave.open(audio_file, "wb") as wav_file:
                    voice.synthesize_wav(text, wav_file, syn_config=synthesis)
                audio_file.seek(0)
                with wave.open(audio_file, "rb") as wav_file:
                    if wav_file.getsampwidth() != 2:
                        raise RuntimeError("Piper вернул неподдерживаемый формат аудио.")
                    samples = np.frombuffer(wav_file.readframes(wav_file.getnframes()), dtype=np.int16)
                    if wav_file.getnchannels() > 1:
                        samples = samples.reshape(-1, wav_file.getnchannels())
                    sd.play(samples, samplerate=wav_file.getframerate(), blocking=True)
            except (OSError, RuntimeError, ValueError, sd.PortAudioError) as error:
                self.on_error("Ошибка локальной озвучки Piper: {}".format(error))
            finally:
                self.on_speech_state(False)

    def _windows_speech_worker(self):
        onecore_voice = self._initialize_onecore_voice()
        if onecore_voice:
            speech, _description, male = onecore_voice
            if not male:
                self.on_error(
                    "Русский мужской голос Windows не найден. Используется доступный русский голос."
                )
            while True:
                text = self._speech_queue.get()
                with self._lock:
                    silent = self._silent
                    preset = dict(self.presets[self._preset_name])
                    rate = self._rate if self._rate is not None else preset["rate"]
                    volume = self._volume if self._volume is not None else preset["volume"]
                if silent:
                    continue
                self.on_speech_state(True)
                try:
                    speech.Rate = max(-10, min(10, int(round((rate - 150) / 15))))
                    speech.Volume = int(round(volume * 100))
                    speech.Speak(text)
                except (
                    OSError,
                    RuntimeError,
                    AttributeError,
                    self._onecore_com_error,
                ) as error:
                    self.on_error("Ошибка синтеза речи Windows: {}".format(error))
                finally:
                    self.on_speech_state(False)
            return

        try:
            import pyttsx3

            engine = pyttsx3.init()
        except (ImportError, RuntimeError, OSError) as error:
            self.on_error("Синтез речи недоступен: {}".format(error))
            return

        voices = engine.getProperty("voices")
        if voices and not any(self._is_russian_voice(voice) for voice in voices):
            self.on_error(
                "Русский голос Windows не найден. Установите русский голосовой пакет для чёткой озвучки."
            )
        elif voices and not any(self._is_russian_male_voice(voice) for voice in voices):
            self.on_error(
                "Русский мужской голос Windows не найден. Установите мужской голосовой пакет; "
                "пока будет использован доступный русский голос."
            )
        while True:
            text = self._speech_queue.get()
            with self._lock:
                silent = self._silent
                preset = dict(self.presets[self._preset_name])
                rate = self._rate if self._rate is not None else preset["rate"]
                volume = self._volume if self._volume is not None else preset["volume"]
            if silent:
                continue
            self.on_speech_state(True)
            try:
                engine.setProperty("rate", rate)
                engine.setProperty("volume", volume)
                matching_voice = self._select_voice(voices, preset.get("voice_hint", ""))
                if matching_voice:
                    engine.setProperty("voice", matching_voice)
                engine.say(text)
                engine.runAndWait()
            except Exception as error:
                self.on_error("Ошибка синтеза речи: {}".format(error))
            finally:
                self.on_speech_state(False)

    def _initialize_onecore_voice(self):
        if os.name != "nt":
            return None
        try:
            import pythoncom
            import win32com.client
        except ImportError:
            return None
        self._onecore_com_error = pythoncom.com_error
        try:
            pythoncom.CoInitialize()
            category = win32com.client.Dispatch("SAPI.SpObjectTokenCategory")
            category.SetId(
                r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices",
                False,
            )
            tokens = category.EnumerateTokens()
            candidates = []
            for index in range(tokens.Count):
                token = tokens.Item(index)
                description = token.GetDescription()
                normalized = description.casefold()
                if any(marker in normalized for marker in ("russian", "ru-ru", "рус")):
                    candidates.append((token, description))
            if not candidates:
                return None
            male_names = (
                "male", "pavel", "dmitry", "dmitri", "dmitriy",
                "sergey", "sergei", "ivan", "nikolay", "andrey",
            )
            selected = next(
                (
                    (token, description)
                    for token, description in candidates
                    if any(name in description.casefold() for name in male_names)
                ),
                candidates[0],
            )
            speech = win32com.client.Dispatch("SAPI.SpVoice")
            speech.Voice = selected[0]
            is_male = any(name in selected[1].casefold() for name in male_names)
            return speech, selected[1], is_male
        except pythoncom.com_error as error:
            self.on_error("Не удалось открыть голос Windows OneCore: {}".format(error))
            return None

    @staticmethod
    def _select_voice(voices, voice_hint):
        descriptions = [(voice, VoiceManager._voice_details(voice)) for voice in voices]
        russian_voices = [
            item for item in descriptions
            if any(marker in item[1] for marker in ("ru-ru", "ru_ru", "russian", "рус"))
        ]
        if voice_hint:
            preferred_russian = next(
                (voice.id for voice, details in russian_voices if voice_hint.casefold() in details),
                None,
            )
            if preferred_russian:
                return preferred_russian
            if voice_hint.casefold() == "male":
                male_names = (
                    "male", "pavel", "dmitry", "dmitri", "dmitriy",
                    "sergey", "sergei", "ivan", "nikolay", "andrey",
                )
                preferred_russian = next(
                    (voice.id for voice, details in russian_voices if any(name in details for name in male_names)),
                    None,
                )
                if preferred_russian:
                    return preferred_russian
        if russian_voices:
            return russian_voices[0][0].id
        if voice_hint:
            return next(
                (voice.id for voice, details in descriptions if voice_hint.casefold() in details),
                None,
            )
        return descriptions[0][0].id if descriptions else None

    @staticmethod
    def _voice_details(voice):
        languages = []
        for language in getattr(voice, "languages", []) or []:
            if isinstance(language, bytes):
                languages.append(language.decode("utf-8", errors="ignore"))
            else:
                languages.append(str(language))
        return "{} {} {}".format(voice.id, voice.name, " ".join(languages)).casefold()

    @staticmethod
    def _is_russian_voice(voice):
        details = VoiceManager._voice_details(voice)
        return any(marker in details for marker in ("ru-ru", "ru_ru", "russian", "рус"))

    @staticmethod
    def _is_russian_male_voice(voice):
        details = VoiceManager._voice_details(voice)
        male_names = (
            "male", "pavel", "dmitry", "dmitri", "dmitriy",
            "sergey", "sergei", "ivan", "nikolay", "andrey",
        )
        return VoiceManager._is_russian_voice(voice) and any(name in details for name in male_names)
