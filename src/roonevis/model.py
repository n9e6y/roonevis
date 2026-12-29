"""The few shapes every other module speaks in. Times are seconds from the start of the recording."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float
    confidence: float | None = None  # 0 to 1, None when the engine gives none
    timed: bool = True  # False: the engine gave the word, but not when it was said


@dataclass(frozen=True)
class Mark:
    """A passage she should listen to."""

    start: float
    end: float
    reason: str  # "seam", "unwritten", "repeat", "unsure", "damaged"


def to_rows(words: list[Word]) -> list[list]:
    return [[w.text, round(w.start, 3), round(w.end, 3), w.confidence] for w in words]


def from_rows(rows: list[list]) -> list[Word]:
    return [Word(t, s, e, c) for t, s, e, c in rows]
