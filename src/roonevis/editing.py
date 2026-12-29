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


Change = tuple[str, int, int, int, int]  # like difflib's: what, from and to in the old words, from and to in the new


def _changes(old: list[str], typed: list[str]) -> list[Change]:
    """What she changed. What is the same at both ends is not compared, so one change stays one change."""
    a, most = 0, min(len(old), len(typed))
    while a < most and old[a] == typed[a]:
        a += 1
    z = 0
    while z < most - a and old[-1 - z] == typed[-1 - z]:
        z += 1
    middle = SequenceMatcher(None, old[a : len(old) - z], typed[a : len(typed) - z], autojunk=False).get_opcodes()
    return [c for c in [("equal", 0, a, 0, a), *((w, i + a, j + a, m + a, n + a) for w, i, j, m, n in middle),
                        ("equal", len(old) - z, len(old), len(typed) - z, len(typed))] if c[1] < c[2] or c[3] < c[4]]


def _both_ways(old: list[str], typed: list[str]) -> list[list[Change]]:
    """Compared from the beginning and from the end. Among repeated words («خب خب») the two answers differ."""
    a, b = len(old), len(typed)
    back = [(w, a - j, a - i, b - n, b - m) for w, i, j, m, n in reversed(_changes(old[::-1], typed[::-1]))]
    return [_changes(old, typed), back]


def apply(words: list[Word], marks: list[Mark], breaks: list[int], texts: dict[int, str],
          heard: Collection[float] = ()) -> tuple[list[Part], list[Mark]]:
    """The paragraphs as she left them, and the doubtful places she has not dealt with.

    `breaks` are the positions where the engine's paragraphs begin, `texts` what she typed, by paragraph.
    A word she kept keeps its time. A doubtful place is dealt with when she changed, removed or added a word in it.
    Between two words we can't know which place she meant, so places there go only if she wrote enough to fill them
    all. And when repeated words leave it open which one she changed, a place goes only if it is dealt with either way.
    A mark too many costs her a click. A mark too few hides speech that nobody wrote.

    `heard` are the places she dealt with one by one, by where they start: those are gone whatever the text says.
    """
    parts: list[Part] = []
    settled: set[Mark] = set()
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
        after = words[b].start if b < len(words) else last
        ways = [_follow(old, typed, changes, marks, heard, reached, after) for changes in _both_ways([w.text for w in old], typed)]
        settled |= ways[0].settled & ways[1].settled
        now = max(ways, key=lambda way: way.fits).words  # the first, if they fit equally well
        reached = max(words[b - 1].end, now[-1].end if now else 0.0)
        at = 0
        for line in lines or [[]]:
            mine = now[at : at + len(line)]
            parts.append(Part(of, mine[0].start if at else words[a].start, mine))
            at += len(line)
    return parts, [m for m in marks if m not in settled and m.start not in heard]


class Way(NamedTuple):
    words: list[Word]
    settled: set[Mark]
    fits: int  # words she changed in places that she says she dealt with, less those elsewhere


def _follow(old: list[Word], typed: list[str], changes: list[Change], marks: list[Mark], heard: Collection[float],
            before: float, after: float) -> Way:
    """The words of one paragraph with their times, if these are the changes she made."""
    now: list[Word] = []
    settled: set[Mark] = set()
    fits = 0
    for what, i, j, m, n in changes:
        if what == "equal":
            now += old[i:j]
            continue
        if what == "insert":
            start = old[i - 1].end if i else before
            end = old[i].start if i < len(old) else after
            inside = [k for k in marks if k.start >= start - 0.01 and k.end <= end + 0.01]
            written = sum(bool(re.search(r"\w", t)) for t in typed[m:n])
            if hers := [k for k in inside if k.start in heard]:  # she said which place, so the others in this pause stay
                start = max(start, hers[0].start)
                end = max(start, min(end, hers[0].end, start + SLOWEST * (n - m)))
                fits += n - m
            else:
                around = {k for k in marks if k.start < start and k.end > end}  # from the word before into the word after
                near = old[i - 1].start if i else start, old[i].end if i < len(old) else end
                if any(k.start in heard and k.start < near[1] and k.end > near[0] for k in marks):
                    inside = []  # she dealt with the word beside this pause, and that explains what she typed
                else:
                    settled |= around
                if inside and written * SLOWEST >= sum(k.end - k.start for k in inside):
                    settled |= set(inside)
                    start, end = max(start, inside[0].start), max(start, min(end, inside[-1].end))
                else:
                    end = max(start, min(end, start + WORD * (n - m)))
        else:
            start, end = old[i].start, old[j - 1].end
            for word in old[i:j]:
                there = {k for k in marks if word.start < k.end and k.start < word.end}
                settled |= there
                fits += 1 if any(k.start in heard for k in there) else -1
        now += _spread(typed[m:n], start, end)
    return Way(now, settled, fits)
