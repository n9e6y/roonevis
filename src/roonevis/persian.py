"""Two operations on Persian text. Never use the second one on her transcripts."""

import re

_LETTERS = str.maketrans({"\u064a": "\u06cc", "\u0643": "\u06a9"})  # Arabic yeh and kaf to the Persian ones


def fix_letters(text: str) -> str:
    """The only change we make to what an engine wrote: the same letter with the Persian code."""
    return text.translate(_LETTERS)


_LOOSE = str.maketrans({"ى": "ی", "أ": "ا", "إ": "ا", "ؤ": "و", "ة": "ه", "ۀ": "ه", "\u200c": " "})
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_MARKS = re.compile(r"[\u064b-\u0655\u0670\u0640]")


def normalise_for_scoring(text: str) -> str:
    """For comparing engines in bench/ only. It throws information away."""
    text = _MARKS.sub("", fix_letters(text)).translate(_LOOSE).translate(_DIGITS)
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())
