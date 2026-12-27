"""Pretend engines for trying the panel without a model or a key.

They do not listen. They write the same sample sentences for every recording, and the panel says so.
"""

import json
import time
from pathlib import Path

import numpy as np

from ..audio import RATE, probe
from ..model import Word

SAMPLE = """خب بچه‌ها، سلام. جلسهٔ پیش رسیدیم به سرعت متوسط، امروز می‌خواهیم ببینیم سرعت در یک لحظه یعنی چی.
فرض کنید از خونه تا مدرسه ده کیلومتره و شما بیست دقیقه‌ای می‌رسید. این می‌شه متوسط.
ولی وسط راه پشت چراغ قرمز وایسادید، اون‌جا سرعتتون صفر بوده. پس متوسط همه‌چیز رو به ما نمی‌گه.
حالا دفترهاتون رو باز کنید، این شکل رو با هم بکشیم.""".split()
STEP = 0.45


def _words(start: float, end: float) -> list[Word]:
    words, n = [], int(start / STEP)
    while n * STEP < end - 0.4:
        if n * STEP >= start and n % 60 < 54:  # a pause every 27 seconds
            words.append(Word(SAMPLE[n % len(SAMPLE)], n * STEP, n * STEP + 0.4, 0.2 if n % 97 == 41 else 0.95))
        n += 1
    return words


class DemoLocal:
    id = "demo-local"

    def hear(self, samples: np.ndarray, start: float) -> list[Word]:
        seconds = len(samples) / RATE
        time.sleep(seconds / 60)
        return _words(start, start + seconds)


class DemoOnline:
    id = "demo-online"
    dollars_per_hour = 0.20

    def send(self, audio: Path, on_sent, stop) -> str:
        time.sleep(1)
        on_sent()
        time.sleep(1)
        return json.dumps({"seconds": probe(audio)})

    def read(self, reply: str) -> list[Word]:
        return _words(0, json.loads(reply)["seconds"])
