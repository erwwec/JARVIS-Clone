# -*- coding: utf-8 -*-
"""GigaAM v3 RNNT speech recognition (onnxruntime, offline).

Mirrors the model shipped with JARVIS PRO: 64-dim log-mel front end,
GRU encoder with 4x subsampling, LSTM prediction network and a joint
network decoded greedily (RNNT, max 3 tokens per encoder step).
"""
from __future__ import annotations

import math
import wave
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16000
N_FFT = 400
WIN_LENGTH = 400
HOP_LENGTH = 160
N_MELS = 64
F_MIN = 0.0
F_MAX = 8000.0
BLANK = 33


def _hz_to_mel(f: np.ndarray | float) -> np.ndarray:
    return 2595.0 * np.log10(1.0 + np.asarray(f, dtype=np.float64) / 700.0)


def _mel_to_hz(m: np.ndarray) -> np.ndarray:
    return 700.0 * (10.0 ** (np.asarray(m, dtype=np.float64) / 2595.0) - 1.0)


def _mel_filterbank() -> np.ndarray:
    """HTK-style triangular filterbank, shape (N_MELS, N_FFT // 2 + 1)."""
    n_bins = N_FFT // 2 + 1
    fft_freqs = np.linspace(0.0, SAMPLE_RATE / 2.0, n_bins)
    mel_points = np.linspace(_hz_to_mel(F_MIN), _hz_to_mel(F_MAX), N_MELS + 2)
    hz_points = _mel_to_hz(mel_points)
    bank = np.zeros((N_MELS, n_bins), dtype=np.float32)
    for m in range(N_MELS):
        left, center, right = hz_points[m], hz_points[m + 1], hz_points[m + 2]
        if right <= left:
            continue
        rising = (fft_freqs - left) / max(center - left, 1e-9)
        falling = (right - fft_freqs) / max(right - center, 1e-9)
        bank[m] = np.clip(np.minimum(rising, falling), 0.0, None)
    return bank


class GigaAMRecognizer:
    def __init__(self, model_dir: str | Path) -> None:
        import onnxruntime as ort

        model_dir = Path(model_dir)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = max(1, min(4, (orthread := __import__("os").cpu_count() or 4)))
        opts.log_severity_level = 3
        providers = ["CPUExecutionProvider"]
        self.encoder = ort.InferenceSession(
            str(model_dir / "v3_rnnt_encoder.int8.onnx"), opts, providers=providers)
        self.decoder = ort.InferenceSession(
            str(model_dir / "v3_rnnt_decoder.int8.onnx"), opts, providers=providers)
        self.joint = ort.InferenceSession(
            str(model_dir / "v3_rnnt_joint.int8.onnx"), opts, providers=providers)
        self.mel_bank = _mel_filterbank()
        self.window = np.hanning(WIN_LENGTH).astype(np.float32)
        self.vocab = self._load_vocab(model_dir / "v3_vocab.txt")

    @staticmethod
    def _load_vocab(path: Path) -> list[str]:
        tokens: list[str] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            symbol, _, _idx = line.rpartition(" ")
            tokens.append(symbol)
        return tokens

    # -- front end --------------------------------------------------------
    def log_mel(self, samples: np.ndarray) -> np.ndarray:
        audio = np.asarray(samples, dtype=np.float32)
        if audio.size < WIN_LENGTH:
            audio = np.pad(audio, (0, WIN_LENGTH - audio.size))
        # Kaldi-style framing with snip_edges: 1 + (n - win) // hop frames
        n_frames = 1 + (audio.size - WIN_LENGTH) // HOP_LENGTH
        if n_frames <= 0:
            n_frames = 1
        frames = np.lib.stride_tricks.sliding_window_view(audio, WIN_LENGTH)[::HOP_LENGTH][:n_frames]
        windowed = frames * self.window
        spectrum = np.fft.rfft(windowed, n=N_FFT, axis=1)
        power = (spectrum.real ** 2 + spectrum.imag ** 2).astype(np.float32)
        mel = power @ self.mel_bank.T
        logmel = np.log(mel + 1e-6)
        # per-utterance mean/variance normalisation, as in the reference pipeline
        mean = float(logmel.mean())
        std = float(logmel.std()) or 1.0
        return ((logmel - mean) / std).T.astype(np.float32)

    # -- inference --------------------------------------------------------
    def transcribe(self, samples: np.ndarray, max_tokens_per_step: int = 3) -> str:
        feats = self.log_mel(samples)
        if feats.shape[1] == 0:
            return ""
        audio_signal = feats[np.newaxis, :, :]
        length = np.array([feats.shape[1]], dtype=np.int64)
        encoded, encoded_len = self.encoder.run(
            ["encoded", "encoded_len"],
            {"audio_signal": audio_signal, "length": length},
        )
        frames = int(encoded_len[0])
        if frames <= 0:
            return ""

        h = np.zeros((1, 1, 320), dtype=np.float32)
        c = np.zeros((1, 1, 320), dtype=np.float32)
        dec, h, c = self.decoder.run(
            ["dec", "h", "c"],
            {"x": np.array([[BLANK]], dtype=np.int64), "h.1": h, "c.1": c},
        )
        emitted: list[int] = []

        for t in range(frames):
            enc_frame = encoded[:, :, t:t + 1]
            for _ in range(max_tokens_per_step):
                logits = self.joint.run(
                    ["joint"],
                    {"enc": enc_frame, "dec": np.transpose(dec, (0, 2, 1))},
                )[0]
                token = int(np.argmax(logits.reshape(-1)))
                # RNNT can legitimately emit the same token repeatedly; unlike
                # CTC, consecutive repeated labels must not be collapsed.
                if token == BLANK:
                    break
                emitted.append(token)
                dec, h, c = self.decoder.run(
                    ["dec", "h", "c"],
                    {"x": np.array([[token]], dtype=np.int64), "h.1": h, "c.1": c},
                )
        return self._decode(emitted)

    def _decode(self, tokens: list[int]) -> str:
        chars: list[str] = []
        for tok in tokens:
            if 0 <= tok < len(self.vocab):
                symbol = self.vocab[tok]
                if symbol in ("<blk>", "\u2581"):
                    chars.append(" ")
                else:
                    chars.append(symbol)
        text = "".join(chars).strip()
        while "  " in text:
            text = text.replace("  ", " ")
        return text


# ---------------------------------------------------------------------------
# audio helpers
# ---------------------------------------------------------------------------
def read_wav(path: str | Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wf:
        channels = wf.getnchannels()
        width = wf.getsampwidth()
        rate = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    if width != 2:
        raise ValueError("only 16-bit PCM is supported")
    data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        data = data.reshape(-1, channels).mean(axis=1)
    return data, rate


def resample(samples: np.ndarray, src_rate: int, dst_rate: int = SAMPLE_RATE) -> np.ndarray:
    if src_rate == dst_rate or samples.size == 0:
        return samples.astype(np.float32)
    duration = samples.size / float(src_rate)
    target_len = max(1, int(round(duration * dst_rate)))
    src_x = np.linspace(0.0, duration, samples.size, endpoint=False)
    dst_x = np.linspace(0.0, duration, target_len, endpoint=False)
    return np.interp(dst_x, src_x, samples).astype(np.float32)
