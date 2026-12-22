"""Native audio capture, GigaAM recognition and cancellable Piper playback."""
from __future__ import annotations

import importlib.util
import shutil
import sys
import tempfile
import threading
from pathlib import Path

import numpy as np
import requests
from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, QUrl, Signal
from PySide6.QtMultimedia import (QtAudio, QAudioFormat, QAudioOutput, QAudioSource,
                                  QMediaDevices, QMediaPlayer)

from .gigaam import GigaAMRecognizer, resample
from .settings import RUNTIME_DIR

MODEL_FILES = ("v3_rnnt_encoder.int8.onnx", "v3_rnnt_decoder.int8.onnx",
               "v3_rnnt_joint.int8.onnx", "v3_vocab.txt")
PIPER_MODEL = RUNTIME_DIR / "piper" / "ru_RU-jarvis-medium.onnx"


def input_devices():
    return list(QMediaDevices.audioInputs())


def pick_input_device(wanted=""):
    return next((d for d in input_devices() if d.description() == wanted),
                QMediaDevices.defaultAudioInput())


def model_dir(settings) -> Path:
    return Path(settings.get("gigaam_model_path") or RUNTIME_DIR / "gigaam").expanduser()


def _piper_command():
    if importlib.util.find_spec("piper") is not None:
        return [sys.executable, "-m", "piper"]
    executable = shutil.which("piper")
    return [executable] if executable else []


def input_problem(settings) -> str:
    if pick_input_device(settings.get("microphone_device", "")).isNull():
        return "Микрофон не найден. Проверьте вход в настройках звука Windows."
    path = model_dir(settings)
    missing = [name for name in MODEL_FILES if not (path / name).is_file()]
    if missing:
        return f"Не хватает файлов GigaAM в {path}: " + ", ".join(missing)
    return ""


def output_problem(settings) -> str:
    if QMediaDevices.defaultAudioOutput().isNull():
        return "Устройство вывода звука не найдено."
    if settings.get("tts_provider") == "fish":
        return "" if settings.get("fish_audio_key") else "Введите API-ключ Fish Audio."
    if settings.get("tts_provider", "sapi") == "piper":
        if not _piper_command() or not PIPER_MODEL.is_file() or not PIPER_MODEL.with_suffix(".onnx.json").is_file():
            return "Для Piper нужен CLI и модель с файлом .onnx.json. Можно выбрать Windows SAPI."
        return ""
    if not shutil.which("powershell.exe"):
        return "Для Windows SAPI нужен Windows PowerShell."
    return ""


def pcm_samples(raw: bytes, format: QAudioFormat) -> np.ndarray:
    """Convert interleaved native Qt PCM to normalized mono floats."""
    sample_format = format.sampleFormat()
    dtype, scale, bias = {
        QAudioFormat.SampleFormat.UInt8: (np.uint8, 128, 128),
        QAudioFormat.SampleFormat.Int16: (np.int16, 32768, 0),
        QAudioFormat.SampleFormat.Int32: (np.int32, 2147483648, 0),
        QAudioFormat.SampleFormat.Float: (np.float32, 1, 0),
    }.get(sample_format, (np.int16, 32768, 0))
    channels = max(1, format.channelCount())
    frame_bytes = np.dtype(dtype).itemsize * channels
    count = len(raw) // frame_bytes
    if count == 0:
        return np.empty(0, dtype=np.float32)
    values = np.frombuffer(raw[:count * frame_bytes], dtype=dtype).astype(np.float32)
    samples = ((values - bias) / scale).reshape(-1, channels).mean(axis=1)
    return samples


class SpeechPause:
    """Track sustained speech and trailing silence in sample time."""

    pause_seconds = 0.75

    def __init__(self, rate: int):
        self.frame_size = round(rate * 0.020)
        self.onset_samples = round(rate * 0.10)
        self.silence_samples = round(rate * self.pause_seconds)
        self.start = None
        self.last_voice = 0
        self._position = 0
        self._run = 0
        self._noise = 0.0015
        self._tail = np.empty(0, dtype=np.float32)

    def add(self, samples: np.ndarray) -> bool:
        data = np.concatenate((self._tail, samples)) if self._tail.size else samples
        complete = data.size - data.size % self.frame_size
        frames = data[:complete].reshape(-1, self.frame_size)
        self._tail = data[complete:].copy()
        for energy in np.sqrt(np.mean(frames * frames, axis=1)):
            self._position += self.frame_size
            threshold = max(0.005, self._noise * 3)
            if energy >= threshold:
                self._run += self.frame_size
                if self.start is None and self._run >= self.onset_samples:
                    self.start = self._position - self._run
                if self.start is not None:
                    self.last_voice = self._position
            else:
                self._run = 0
                self._noise = self._noise * 0.97 + float(energy) * 0.03
        return self.start is not None and self._position - self.last_voice >= self.silence_samples


class Recognizer(QObject):
    partial = Signal(str)
    final = Signal(str)
    level = Signal(float)
    error = Signal(str)
    state_changed = Signal(str)
    _loaded = Signal(int, object, object, str)
    _decoded = Signal(int, object, str, str)

    def __init__(self, settings) -> None:
        super().__init__()
        self.settings = settings
        self._state = "idle"
        self._generation = 0
        self._source = self._io = None
        self._engine = self._engine_path = None
        self._samples = []
        self._decode_lock = threading.Lock()
        self._pending_clip = None
        self._decoded_clip = None
        self._timer = QTimer(self, interval=650)
        self._timer.timeout.connect(self._partial)
        self._loaded.connect(self._model_ready)
        self._decoded.connect(self._result)

    @property
    def state(self):
        return self._state

    def _state_to(self, state):
        self._state = state
        self.state_changed.emit(state)

    def start(self):
        problem = input_problem(self.settings)
        if problem:
            self.error.emit(problem)
            return
        self.abort()
        generation = self._generation
        path = model_dir(self.settings)
        needs_model = self._engine is None or path != self._engine_path
        if needs_model:
            self._engine = None
        if not self._open_capture() or not needs_model:
            return

        def load():
            try:
                self._loaded.emit(generation, path, GigaAMRecognizer(path), "")
            except Exception:
                self._loaded.emit(generation, path, None, f"Не удалось загрузить GigaAM: {path}")

        threading.Thread(target=load, daemon=True).start()

    def _model_ready(self, generation, path, engine, error):
        if generation != self._generation:
            return
        if error:
            self._fail(error)
            return
        self._engine, self._engine_path = engine, path
        if self._state == "decoding":
            self._decode()
        else:
            self._partial()

    def _open_capture(self):
        device = pick_input_device(self.settings.get("microphone_device", ""))
        if device.isNull():
            self._fail("Микрофон отключён.")
            return False
        self._format = device.preferredFormat()
        self._source = QAudioSource(device, self._format, self)
        self._io = self._source.start()
        if self._io is None or self._source.error() != QtAudio.Error.NoError:
            self._fail("Не удалось открыть микрофон.")
            return False
        self._samples = []
        self._sample_count = 0
        self._speech = SpeechPause(self._format.sampleRate())
        self._io.readyRead.connect(self._read)
        self._state_to("listening")
        self._timer.start()
        return True

    def _read(self):
        if self._io is None:
            return
        raw = bytes(self._io.readAll())
        samples = pcm_samples(raw, self._format)
        if not samples.size:
            return
        sensitivity = float(self.settings.get("recognition_sensitivity", 130)) / 130
        samples = np.clip(samples * sensitivity, -1, 1)
        self._capture_samples(samples)

    def _capture_samples(self, samples):
        if self._state != "listening":
            return
        self._samples.append(samples)
        self._sample_count += samples.size
        self.level.emit(min(1.0, float(np.sqrt(np.mean(samples ** 2))) * 12))
        if self._speech.add(samples):
            self.stop()
        elif self._sample_count >= self._format.sampleRate() * 20:
            if self._speech.start is None:
                self.abort()
                self.final.emit("")
            else:
                self.stop()
        elif self._speech.start is not None:
            if self._sample_count - self._speech.last_voice >= self._format.sampleRate() * 0.12:
                self._decode()

    def _partial(self):
        if self._source is not None and self._source.error() != QtAudio.Error.NoError:
            self._fail("Связь с микрофоном потеряна.")
            return
        if self._state == "listening" and self._speech.start is not None:
            if self._sample_count - self._speech.start >= self._format.sampleRate() / 2:
                self._decode()

    def _clip_bounds(self):
        if self._speech.start is None:
            return 0, self._sample_count
        # Keep short margins for quiet consonants. Long silence skews GigaAM normalization.
        rate = self._format.sampleRate()
        first = max(0, self._speech.start - round(rate * 0.07))
        last = min(self._sample_count, self._speech.last_voice + round(rate * 0.12))
        return first, last

    def _decode(self):
        if self._engine is None or self._pending_clip is not None:
            return
        clip = self._clip_bounds()
        if self._decoded_clip and self._decoded_clip[0] == clip:
            if self._state == "decoding":
                self._finish_decode(*self._decoded_clip[1:])
            return

        generation, engine = self._generation, self._engine
        first, last = clip
        audio = np.concatenate(self._samples)[first:last]
        rate = self._format.sampleRate()
        self._pending_clip = clip

        def work():
            try:
                with self._decode_lock:
                    if generation != self._generation:
                        return
                    text = engine.transcribe(resample(audio, rate))
                self._decoded.emit(generation, clip, text, "")
            except Exception:
                self._decoded.emit(generation, clip, "", "GigaAM не удалось распознать запись.")

        threading.Thread(target=work, daemon=True).start()

    def _result(self, generation, clip, text, error):
        if generation != self._generation:
            return
        self._pending_clip = None
        self._decoded_clip = clip, text, error
        if self._state == "decoding":
            self._decode()
        elif self._state == "listening" and text:
            self.partial.emit(text)

    def accept_partial(self, text: str) -> bool:
        """Stop the recording if the accepted transcript covers all voiced samples."""
        if self._state != "listening" or self._decoded_clip is None:
            return False
        (_, last), decoded, error = self._decoded_clip
        if error or text != decoded or last < self._speech.last_voice:
            return False
        self.abort()
        return True

    def _finish_decode(self, text, error):
        self._state_to("idle")
        if error:
            self.error.emit(error)
        else:
            self.final.emit(text)

    def _close(self):
        self._timer.stop()
        source, self._source = self._source, None
        self._io = None
        if source is not None:
            source.stop()
            source.deleteLater()
        self.level.emit(0.0)

    def stop(self):
        if self._state != "listening":
            self.abort()
            return
        self._close()
        if self._sample_count < self._format.sampleRate() * 0.35:
            self._state_to("idle")
            self.final.emit("")
            return
        self._state_to("decoding")
        self._decode()

    def abort(self):
        self._generation += 1
        self._pending_clip = self._decoded_clip = None
        self._close()
        self._samples = []
        self._state_to("idle")

    def _fail(self, error):
        self.abort()
        self.error.emit(error)


class Speaker(QObject):
    speaking_changed = Signal(bool)
    error = Signal(str)
    _fish_done = Signal(int, bytes)

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self._output = QAudioOutput(self)
        self._player = QMediaPlayer(self)
        self._player.setAudioOutput(self._output)
        self._player.playbackStateChanged.connect(
            lambda state: self.speaking_changed.emit(state == QMediaPlayer.PlayingState))
        self._player.errorOccurred.connect(lambda *_: self.error.emit("Не удалось воспроизвести речь."))
        self._directory = None
        self._process = None
        self._generation = 0
        self._fish_done.connect(self._play_fish)
        self.set_volume(float(settings.get("tts_volume", 1)))

    def set_volume(self, value):
        self._output.setVolume(max(0.0, min(1.0, value)))

    def speak(self, text):
        if not text.strip():
            return
        self.stop()
        if problem := output_problem(self.settings):
            self.error.emit(problem)
            return
        self._directory = tempfile.TemporaryDirectory(prefix="jarvis-voice-")
        generation = self._generation
        provider = self.settings.get("tts_provider", "sapi")
        if provider == "fish":
            key = self.settings.get("fish_audio_key")
            reference = self.settings.get("fish_audio_reference_id", "")
            def fish():
                try:
                    payload = {"text": text, "format": "mp3"}
                    if reference:
                        payload["reference_id"] = reference
                    response = requests.post("https://api.fish.audio/v1/tts", json=payload,
                                             headers={"Authorization": f"Bearer {key}"}, timeout=45)
                    response.raise_for_status()
                    self._fish_done.emit(generation, response.content)
                except requests.RequestException:
                    self._fish_done.emit(generation, b"")
            threading.Thread(target=fish, daemon=True).start()
            return

        path = Path(self._directory.name) / "voice.wav"
        process = self._process = QProcess(self)
        if provider == "piper":
            args = [*_piper_command(), "-m", str(PIPER_MODEL), "-f", str(path)]
        else:
            script = (
                "$ErrorActionPreference='Stop'; "
                "[Console]::InputEncoding=[Text.UTF8Encoding]::new($false); "
                "Add-Type -AssemblyName System.Speech; "
                "$voice = [System.Speech.Synthesis.SpeechSynthesizer]::new(); "
                "try { $voice.SelectVoiceByHints('NotSet','NotSet',0,[Globalization.CultureInfo]::GetCultureInfo('ru-RU')) } catch {}; "
                "$voice.SetOutputToWaveFile($env:JARVIS_WAVE_FILE); "
                "$voice.Speak([Console]::In.ReadToEnd()); $voice.Dispose()"
            )
            env = QProcessEnvironment.systemEnvironment()
            env.insert("JARVIS_WAVE_FILE", str(path))
            process.setProcessEnvironment(env)
            args = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script]
        process.setStandardOutputFile(QProcess.nullDevice())
        process.setStandardErrorFile(QProcess.nullDevice())

        def started():
            process.write((" ".join(text.split()) + "\n").encode("utf-8"))
            process.closeWriteChannel()

        def finished(code, _status):
            if generation == self._generation:
                if code == 0 and path.exists() and path.stat().st_size > 44:
                    self._play(path)
                else:
                    self.error.emit("Не удалось синтезировать речь. Проверьте движок и файлы модели.")
            if process is self._process:
                self._process = None
            process.deleteLater()

        process.started.connect(started)
        process.finished.connect(finished)
        process.errorOccurred.connect(lambda error: self.error.emit("Не удалось запустить синтезатор.")
                                      if error == QProcess.ProcessError.FailedToStart else None)
        process.start(args[0], args[1:])

    def _play_fish(self, generation, audio):
        if generation != self._generation:
            return
        if not audio:
            self.error.emit("Fish Audio не вернул звук. Проверьте ключ и подключение.")
            return
        path = Path(self._directory.name) / "voice.mp3"
        path.write_bytes(audio)
        self._play(path)

    def _play(self, path):
        self._player.setSource(QUrl.fromLocalFile(str(path)))
        self._player.play()

    def stop(self):
        self._generation += 1
        if self._process is not None:
            process, self._process = self._process, None
            process.kill()
            process.waitForFinished(300)
        self._player.stop()
        self._player.setSource(QUrl())
        if self._directory is not None:
            self._directory.cleanup()
            self._directory = None
