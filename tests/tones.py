"""Recordings whose exact words we know, and an engine that really listens to them.

Each word is a short tone, and its pitch says which word it is. So a test can decode, cut, hear, join and save
like the real app, and then compare every word. No model and no network.
"""

import random
import wave
from pathlib import Path

import numpy as np

from roonevis.audio import RATE
from roonevis.model import Word

VOCABULARY = 60


def name(n: int) -> str:
    return f"واژه{n}"


def make(path: Path, seconds: float, seed: int = 0, pauses: float = 0.12, silence: tuple[float, float] | None = None,
         speech_from: float = 0.05) -> list[str]:
    """Write a wav file and return its words."""
    rng = random.Random(seed)
    noise = np.random.default_rng(seed)
    sound = noise.normal(0, 0.0005, round(seconds * RATE))
    words, at = [], speech_from
    while True:
        long = rng.uniform(0.15, 0.45)
        if at + long > seconds - 0.05:
            break
        if silence and at + long > silence[0] and at < silence[1]:
            at = silence[1]
            continue
        n = rng.randrange(VOCABULARY)
        first, count = round(at * RATE), round(long * RATE)
        shape = np.minimum(1, np.minimum(np.arange(count), np.arange(count)[::-1]) / (0.01 * RATE))
        sound[first : first + count] += 0.3 * shape * np.sin(2 * np.pi * (400 + 50 * n) * np.arange(count) / RATE)
        words.append(name(n))
        at += long + (rng.uniform(0.2, 1.0) if rng.random() < pauses else 0.04)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
    return words


class ToneEngine:
    id = "tones"
    longest = 0.0

    def __init__(self, on_hear=lambda: None):
        self.on_hear = on_hear

    def hear(self, samples: np.ndarray, start: float) -> list[Word]:
        self.on_hear()
        ToneEngine.longest = max(ToneEngine.longest, len(samples) / RATE)
        step = RATE // 100
        frames = samples[: len(samples) // step * step].reshape(-1, step)
        loud = np.sqrt((frames**2).mean(axis=1)) > 0.05
        edges = np.flatnonzero(np.diff(np.concatenate(([0], loud.astype(int), [0]))))
        words = []
        for a, b in zip(edges[::2], edges[1::2]):
            part = samples[a * step : b * step]
            if len(part) < 0.05 * RATE:
                continue
            power = np.abs(np.fft.rfft(part * np.hanning(len(part)), 2 * RATE))
            n = round((np.argmax(power) / 2 - 400) / 50)
            words.append(Word(name(n), start + a / 100, start + b / 100))
        return words
