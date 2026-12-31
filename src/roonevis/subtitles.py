"""A finished text as subtitles (.srt). Every word of the text is in exactly one of them."""

import re

from .model import Word
from .persian import fix_letters

LINE = 42  # letters. Two lines of this length fit on a phone too.
LONGEST = 6.0  # seconds that one subtitle covers
PAUSE = 1.0  # after a pause this long a new one begins
SHORTEST = 1.0  # a shorter one can't be read
_ENDS = re.compile(r"[.!?؟…][»\")\]]*$")
_MARK = "\u200f"  # invisible: some players put the full stop on the wrong side without it


def _cues(parts: list[list[Word]]) -> list[list[Word]]:
    cues: list[list[Word]] = []
    for part in parts:
        now: list[Word] = []
        for word in part:
            if now and (word.start - now[-1].end >= PAUSE or word.end - now[0].start > LONGEST
                        or len(" ".join(w.text for w in [*now, word])) > 2 * LINE
                        or (_ENDS.search(now[-1].text) and now[-1].end - now[0].start >= SHORTEST)):
                cues.append(now)
                now = []
            now.append(word)
        if now:
            cues.append(now)
    return cues


def _lines(text: str) -> list[str]:
    """One line, or two of about the same length."""
    words = text.split()
    if len(text) <= LINE or len(words) < 2:
        return [" ".join(words)]
    halves = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
    return list(min(halves, key=lambda half: max(map(len, half))))


def _clock(ms: int) -> str:
    return f"{ms // 3_600_000:02}:{ms // 60_000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def srt(parts: list[list[Word]]) -> bytes:
    cues = _cues(parts)
    starts: list[int] = []
    for cue in cues:
        # Words she typed can stand at one single moment. Then the next subtitle waits until this one can be read.
        earliest = starts[-1] + round(SHORTEST * 1000) if starts else 0
        starts.append(max(round(cue[0].start * 1000), earliest))
    blocks = []
    for n, cue in enumerate(cues):
        end = max(round(max(w.end for w in cue) * 1000), starts[n] + round(SHORTEST * 1000))
        if n + 1 < len(cues):
            end = min(end, starts[n + 1])
        text = "\n".join(_MARK + line + _MARK for line in _lines(fix_letters(" ".join(w.text for w in cue))))
        blocks.append(f"{n + 1}\n{_clock(starts[n])} --> {_clock(end)}\n{text}\n")
    return "\n".join(blocks).encode()
