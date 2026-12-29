"""Joining the words of neighbouring pieces. Pure functions.

Both neighbours hear the seconds around a cut. A word both heard at nearly the same time is written once.
A word only one of them heard is kept when in doubt, and the seam is reported.
See `.claude/skills/long-audio` for the reasoning and `bench/join_simulation.py` for the stress test.
"""

from dataclasses import dataclass, replace

from .model import Word
from .persian import bare
from .tuning import Tuning


_PUNCTUATION = str.maketrans("", "", ".,:;!?…،؛؟«»\"")  # says how it was said. Other signs can change what was said.


@dataclass(frozen=True)
class Seam:
    at: float
    uncertain: bool  # the two hearings differ somewhere: logged
    doubtful: bool  # they differ right at the cut: shown to her


def _pair(left: list[Word], right: list[Word], tolerance: float) -> list[tuple[int, int]]:
    """Pair equal words, in order, only if close in time. Most pairs win, then the closest times.

    Signs around a word don't count. The two sides often disagree about them, and a word without its pair can be written
    twice or not at all when its two times fall on different sides of the cut.
    """
    n, m = len(left), len(right)
    said, again = [bare(w.text) for w in left], [bare(w.text) for w in right]

    def gain(i: int, j: int) -> float | None:
        apart = abs(left[i].start - right[j].start)
        return -apart if said[i] == again[j] and apart <= tolerance else None

    best = [[(0, 0.0)] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            options = [best[i + 1][j], best[i][j + 1]]
            g = gain(i, j)
            if g is not None:
                count, total = best[i + 1][j + 1]
                options.append((count + 1, total + g))
            best[i][j] = max(options)

    pairs, i, j = [], 0, 0
    while i < n and j < m:
        g = gain(i, j)
        count, total = best[i + 1][j + 1]
        if g is not None and best[i][j] == (count + 1, total + g):
            pairs.append((i, j))
            i, j = i + 1, j + 1
        elif best[i][j] == best[i + 1][j]:
            i += 1
        else:
            j += 1
    return pairs


def spread(words: list[Word], start: float, end: float) -> list[Word]:
    """Times for words that came without them: evenly over the part they were heard in. Only a guess."""
    step = (end - start) / max(1, len(words))
    return [replace(w, start=start + i * step, end=start + (i + 1) * step) for i, w in enumerate(words)]


def _all_of_both(left: list[Word], right: list[Word], cut: float) -> tuple[list[Word], Seam]:
    """Guessed times say nothing about which word is which. So drop none: the seconds around the cut may be there twice."""
    words: list[Word] = []
    for word in left + right:
        start = max(word.start, words[-1].start if words else 0.0)
        words.append(replace(word, start=start, end=max(start, word.end)))
    return words, Seam(cut, True, True)


def join(left: list[Word], right: list[Word], cut: float, tuning: Tuning) -> tuple[list[Word], Seam]:
    if (left and not left[-1].timed) or (right and not right[0].timed):
        return _all_of_both(left, right, cut)
    reach = tuning.context + tuning.pair_tolerance
    split = len(left)
    while split and left[split - 1].start > cut - reach:
        split -= 1
    settled, tail = left[:split], left[split:]
    ahead = 0
    while ahead < len(right) and right[ahead].start < cut + reach:
        ahead += 1
    head, rest = right[:ahead], right[ahead:]

    pairs = _pair(tail, head, tuning.pair_tolerance)
    # Each side knows the signs of its own words best. After the cut the left one hears its sound end, and often writes
    # a full stop there that nobody said. The times stay, so that the order can't change.
    differ = [(tail[i], head[j]) for i, j in pairs if tail[i].text != head[j].text]
    for i, j in pairs:
        if tail[i].start >= cut:
            tail[i] = replace(tail[i], text=head[j].text)
    paired_left = {i for i, _ in pairs}
    paired_right = {j for _, j in pairs}
    alone_left = [w for i, w in enumerate(tail) if i not in paired_left]
    alone_right = [w for j, w in enumerate(head) if j not in paired_right]

    def no_rival(word: Word, others: list[Word]) -> bool:
        return all(abs(word.start - o.start) > tuning.near for o in others)

    kept = [(w.start, 0, i, w) for i, w in enumerate(tail)
            if i in paired_left or w.start < cut or no_rival(w, alone_right)]
    kept += [(w.start, 1, j, w) for j, w in enumerate(head)
             if j not in paired_right and (w.start >= cut or no_rival(w, alone_left))]

    # Words at the outer edge of the shared zone may be cut off for one side. Ignore those.
    apart = [abs(w.start - cut) for w in alone_left + alone_right]
    meaning = any(a.text.translate(_PUNCTUATION) != b.text.translate(_PUNCTUATION) for a, b in differ)
    seam = Seam(cut, bool(differ) or any(a <= tuning.context - tuning.near for a in apart),
                meaning or any(a <= tuning.near for a in apart))
    return settled + [w for *_, w in sorted(kept, key=lambda k: k[:3])] + rest, seam


def join_all(pieces: list[tuple[float, list[Word]]], tuning: Tuning) -> tuple[list[Word], list[Seam]]:
    """`pieces` holds (start of the piece's own part, words it heard), in order."""
    words: list[Word] = []
    seams: list[Seam] = []
    for index, (start, heard) in enumerate(pieces):
        if index == 0:
            words = list(heard)
            continue
        words, seam = join(words, heard, start, tuning)
        seams.append(seam)
    return words, seams
