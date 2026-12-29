"""Finding passages she should listen to. Checks mark. They never change or remove a word."""

from dataclasses import replace

import numpy as np

from .audio import FRAME
from .joining import Seam
from .model import Mark, Word
from .persian import bare
from .tuning import Tuning


def unwritten(words: list[Word], levels: np.ndarray, duration: float, tuning: Tuning) -> list[Mark]:
    """Long stretches as loud as speech where the engine wrote nothing."""
    low, high = np.percentile(levels, [10, 95])
    if high - low < 10:
        return []  # no clear difference between speech and silence: loudness can't tell us anything
    loud = levels > low + 0.5 * (high - low)
    marks = []
    ends = [0.0] + [w.end for w in words]
    starts = [w.start for w in words] + [duration]
    for a, b in zip(ends, starts):
        if b - a < tuning.unwritten_speech:
            continue
        frames = np.flatnonzero(loud[round(a / FRAME) : round(b / FRAME)])
        if len(frames) * FRAME >= tuning.unwritten_speech:
            marks.append(Mark(a + frames[0] * FRAME, a + (frames[-1] + 1) * FRAME, "unwritten"))
    return marks


def repeats(words: list[Word], longest: int = 8) -> list[Mark]:
    """The same phrase three times in a row. A single word needs four: teachers do say «خب خب خب»."""
    texts = [bare(w.text) for w in words]
    marks, i = [], 0
    while i < len(texts):
        for size in range(1, longest + 1):
            times = 1
            while texts[i + times * size : i + (times + 1) * size] == texts[i : i + size]:
                times += 1
                if i + times * size > len(texts):
                    break
            if times >= (4 if size == 1 else 3):
                last = i + times * size - 1
                marks.append(Mark(words[i].start, words[last].end, "repeat"))
                i = last
                break
        i += 1
    return marks


def unsure(words: list[Word], tuning: Tuning) -> list[Mark]:
    return [Mark(w.start, w.end, "unsure") for w in words
            if w.confidence is not None and w.confidence < tuning.unsure_below]


def tidy(marks: list[Mark]) -> list[Mark]:
    """In order, with touching marks merged. But sound that nobody wrote stays a place of its own, one for each
    pause: she could deal with the word beside it, and never learn that half a minute is missing."""
    missing = [m for m in marks if m.reason == "unwritten"]
    starts = {m.start for m in missing}
    others = [replace(m, start=m.start + 0.001) if m.start in starts else m  # a place is known by where it starts
              for m in _merged([m for m in marks if m.reason != "unwritten"])]
    return sorted(missing + others, key=lambda m: (m.start, m.end))


def _merged(marks: list[Mark]) -> list[Mark]:
    result: list[Mark] = []
    for mark in sorted(marks, key=lambda m: (m.start, m.end)):
        if result and mark.start <= result[-1].end + 0.3:
            last = result[-1]
            result[-1] = Mark(last.start, max(last.end, mark.end), last.reason)
        else:
            result.append(mark)
    return result


def all_marks(words: list[Word], levels: np.ndarray, duration: float, seams: list[Seam],
              damaged: list[float], tuning: Tuning) -> list[Mark]:
    return tidy(
        unwritten(words, levels, duration, tuning)
        + repeats(words)
        + unsure(words, tuning)
        + [Mark(max(0, s.at - tuning.near), s.at + tuning.near, "seam") for s in seams if s.doubtful]
        + [Mark(max(0, at - 0.5), at + 0.5, "damaged") for at in damaged]
    )
