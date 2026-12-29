"""Pretend engines for trying the panel without a model or a key.

They do not listen. They write the same sample for every recording, and the panel says so. The sample is the builder's
own recording if `bench/sample.py` has heard one, so that the text and the sound fit together. Otherwise an invented lesson.
"""

import json
import os
import time
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..audio import RATE, probe
from ..model import Word, from_rows

# Only in a copy of the source. It holds real people's words, so it is in no release and not in git.
REAL = Path(os.environ.get("ROONEVIS_SAMPLE") or Path(__file__).resolve().parents[3] / "bench" / "hyps" / "sample.json")

SAMPLE = """خب بچه‌ها، سلام. جلسهٔ پیش رسیدیم به سرعت متوسط، امروز می‌خواهیم ببینیم سرعت در یک لحظه یعنی چی.
فرض کنید از خونه تا مدرسه ده کیلومتره و شما بیست دقیقه‌ای می‌رسید. این می‌شه متوسط.
ولی وسط راه پشت چراغ قرمز وایسادید، اون‌جا سرعتتون صفر بوده. پس متوسط همه‌چیز رو به ما نمی‌گه.
حالا دفترهاتون رو باز کنید، این شکل رو با هم بکشیم.""".split()
STEP = 0.45


@lru_cache
def real() -> dict | None:
    """The first recording that `bench/sample.py` heard."""
    return json.loads(REAL.read_text(encoding="utf-8"))[0] if REAL.exists() else None


def _words(start: float, end: float) -> list[Word]:
    if sample := real():
        said, long = from_rows(sample["words"]), sample["seconds"]  # a longer recording gets it more than once
        return [Word(w.text, at + w.start, at + w.end, w.confidence)
                for at in (lap * long for lap in range(int(start // long), int(end // long) + 1))
                for w in said if at + w.start >= start and at + w.end <= end]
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
    takes_long = True

    def send(self, audio: Path, on_sent, stop) -> str:
        time.sleep(1)
        on_sent()
        time.sleep(1)
        return json.dumps({"seconds": probe(audio)})

    def credit(self) -> dict:
        return {"left": 4.15, "used": 0.85}

    def read(self, reply: str) -> list[Word]:
        return _words(0, json.loads(reply)["seconds"])
