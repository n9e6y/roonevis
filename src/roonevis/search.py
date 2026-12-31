"""Finding words in her texts. Only for comparing: nothing here changes a text.

Persian is written in several ways: «می‌کنه», «می کنه» and «میکنه» are one word, and so are the Arabic and the Persian ی.
So both sides are folded first. A folded text keeps one separator for each gap between words, so we can count back to the word.
"""

import re
from typing import NamedTuple

from .persian import _DIGITS, _MARKS, fix_letters

_SAME = str.maketrans({"ى": "ی", "ئ": "ی", "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ؤ": "و", "ة": "ه", "ۀ": "ه"})
_UNSEEN = re.compile("[\u200d-\u200f\u2060\u00ad]")
# Between two words is "\n", or "\v" where many people write no gap at all: after «می» and before «ها» and «تر».
_PREFIX = re.compile(r"(?<!\w)(ن?می)\u200c?\n(?=\w)")
_SUFFIX = re.compile(r"(?<=\w)\n(?=(?:ها(?:ی|یی|یم|یت|یش|یمان|یتان|یشان)?|تر|ترین)(?![\w\u200c]))")
_SMALL, _BIG = "[\v\u200c]", "[\v\u200c]*[\n ][\n \v\u200c]*"
_VERB = re.compile("(ن?می)(.+)")
BEFORE, AFTER = 8, 14  # words shown around a place


class Hit(NamedTuple):
    first: int  # the first and the last word of it
    last: int


def fold(words: list[str]) -> str:
    """`words` have no spaces inside."""
    text = fix_letters("\n".join(words)).translate(_SAME).translate(_DIGITS).lower()
    text = re.sub(r"(?:[^\w\n\u200c]|_)+", " ", _UNSEEN.sub("", _MARKS.sub("", text)))
    return _SUFFIX.sub("\v", _PREFIX.sub("\\1\v", text))


def pattern(query: str) -> re.Pattern | None:
    """What she looks for, from the beginning of a word: «کتاب» finds «کتاب‌ها» too. None if there is too little to look for."""
    first, *rest = re.split(r"(\W+)", fold(query.split()).strip("\n \v\u200c"))
    if len(first) + sum(map(len, rest[1::2])) < 2:
        return None
    looked, before = r"(?<!\w)" + _letters(first), first
    for gap, word in zip(rest[::2], rest[1::2]):
        # The gap she typed, or another one. Where the other one could be a different word, only the whole word counts:
        # «کتاب‌ها» is «کتاب ها» but not «کتاب هادی», and «می‌دان» is not «میدان».
        same, other = (f"(?:{_SMALL}*|{_BIG})", None) if set(gap) & set("\n ") else (f"{_SMALL}*", _BIG)
        if before in ("می", "نمی"):
            same, other = f"{_SMALL}+", f"(?:{_BIG})?"
        looked += f"(?:{same}{_letters(word)}" + (f"|{other}{_letters(word)}(?!\\w))" if other else ")")
        before = word
    return re.compile(looked)


def _letters(word: str) -> str:
    """One word she typed without a gap. The text may have a small one: «کتابها» is «کتاب‌ها»."""
    def close(letters: str) -> str:
        return f"{_SMALL}*".join(map(re.escape, letters))

    if verb := _VERB.fullmatch(word):  # «میکنه» is «می‌کنه», but «میز» is not the beginning of «می‌زند»
        start, end = map(close, verb.groups())
        return f"(?:{start}{end}|{start}{_SMALL}+{end}(?!\\w))"
    return close(word)


def find(looked: re.Pattern, folded: str) -> list[Hit]:
    hits, at, gone = [], 0, 0
    for match in looked.finditer(folded):
        gone += _gaps(folded, at, match.start())
        at = match.start()
        hits.append(Hit(gone, gone + _gaps(folded, at, match.end())))
    return hits


def _gaps(folded: str, start: int, end: int) -> int:
    return folded.count("\n", start, end) + folded.count("\v", start, end)


def around(words: list[str], hit: Hit) -> tuple[str, str, str]:
    """The words before it, itself, and after it, as they are in her text."""
    a, b = hit.first, hit.last + 1
    return tuple(fix_letters(" ".join(w)) for w in (words[max(0, a - BEFORE):a], words[a:b], words[b:b + AFTER]))
