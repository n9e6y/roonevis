"""Her own corrections, laid over what the engine wrote. The engine's words are never changed or thrown away.

We keep only what she typed, for each paragraph she touched. Everything else follows from that, so saving the same
thing twice changes nothing, and going back to the original is always possible.
"""

import re
from collections.abc import Collection
from difflib import SequenceMatcher
from itertools import pairwise
from typing import NamedTuple

from .model import Mark, Word


SLOWEST = 2.0  # seconds of sound that one added word can account for
WORD = 0.4  # how long an added word lasts when we know nothing better


class Part(NamedTuple):
    of: int  # the engine's paragraph it comes from. She can split one into several.
    start: float
    words: list[Word]


def same(text: str, words: list[Word]) -> bool:
    """She typed back what was there."""
    return "\n" not in text.strip() and text.split() == " ".join(w.text for w in words).split()


def _spread(texts: list[str], start: float, end: float) -> list[Word]:
    """Times for words that nobody timed: evenly over the place where they were typed."""
    step = max(0.0, end - start) / max(1, len(texts))
    return [Word(t, start + i * step, start + (i + 1) * step) for i, t in enumerate(texts)]


def apply(words: list[Word], marks: list[Mark], breaks: list[int], texts: dict[int, str],
          heard: Collection[float] = ()) -> tuple[list[Part], list[Mark]]:
    """The paragraphs as she left them, and the doubtful places she has not dealt with.

    `breaks` are the positions where the engine's paragraphs begin, `texts` what she typed, by paragraph.
    A word she kept keeps its time. A doubtful place is dealt with when she changed, removed or added a word in it.
    Between two words we can't know which place she meant, so places there go only if she wrote enough to fill them
    all. A mark too many costs her a click. A mark too few hides speech that nobody wrote.

    `heard` are the places she dealt with one by one, by where they start: those are gone whatever the text says.
    """
    parts: list[Part] = []
    gone: list[Word] = []
    settled: list[Mark] = []
    last = max([w.end for w in words[-1:]] + [m.end for m in marks[-1:]], default=0.0)
    reached = 0.0  # where the paragraph before ends, with what she added there
    for of, (a, b) in enumerate(pairwise([*breaks, len(words)])):
        if of not in texts:
            parts.append(Part(of, words[a].start, words[a:b]))
            reached = words[b - 1].end
            continue
        old = [Word(t, w.start, w.end, w.confidence) for w in words[a:b] for t in w.text.split()]
        lines = [line.split() for line in texts[of].splitlines() if line.split()]
        typed = [t for line in lines for t in line]
        now: list[Word] = []
        for what, i, j, m, n in SequenceMatcher(None, [w.text for w in old], typed, autojunk=False).get_opcodes():
            if what == "equal":
                now += old[i:j]
                continue
            if what == "insert":
                start = old[i - 1].end if i else reached
                end = old[i].start if i < len(old) else words[b].start if b < len(words) else last
                around = [k for k in marks if k.start < start and k.end > end]  # from the word before into the word after
                inside = [k for k in marks if k.start >= start - 0.01 and k.end <= end + 0.01 and k not in settled]
                written = sum(bool(re.search(r"\w", t)) for t in typed[m:n])
                if inside and written * SLOWEST >= sum(k.end - k.start for k in inside):
                    settled += inside
                    start, end = max(start, inside[0].start), max(start, min(end, inside[-1].end))
                elif hers := [k for k in inside if k.start in heard]:  # she typed there, so not in another place in this pause
                    start = max(start, hers[0].start)
                    end = max(start, min(end, hers[0].end, start + SLOWEST * (n - m)))
                else:
                    end = max(start, min(end, start + WORD * (n - m)))
                settled += around
            else:
                start, end = old[i].start, old[j - 1].end
                gone += old[i:j]
            now += _spread(typed[m:n], start, end)
        reached = max(words[b - 1].end, now[-1].end if now else 0.0)
        at = 0
        for line in lines or [[]]:
            mine = now[at : at + len(line)]
            parts.append(Part(of, mine[0].start if at else words[a].start, mine))
            at += len(line)
    left = [m for m in marks if m not in settled and m.start not in heard and not any(w.start < m.end and m.start < w.end for w in gone)]
    return parts, left
