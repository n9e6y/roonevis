"""Paragraphs and text files."""

import hashlib
import os
from pathlib import Path

from .model import Word
from .persian import fix_letters
from .tuning import Tuning


def paragraphs(words: list[Word], tuning: Tuning) -> list[list[Word]]:
    result: list[list[Word]] = []
    for word in words:
        if result:
            pause = word.start - result[-1][-1].end
            long_enough = word.start - result[-1][0].start >= tuning.paragraph_soft_after
            if pause < tuning.paragraph_pause and not (long_enough and pause >= tuning.paragraph_soft_pause):
                result[-1].append(word)
                continue
        result.append([word])
    return result


def as_text(words: list[Word], tuning: Tuning) -> str:
    parts = (" ".join(fix_letters(w.text) for w in p) for p in paragraphs(words, tuning))
    return "\n\n".join(parts) + "\n"


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write(text: str, folder: Path, stem: str, ours: tuple[str, str] | None = None) -> tuple[Path, str]:
    """Write a new file and return its path and fingerprint.

    `ours` is the path and fingerprint of what we wrote for this recording before. We replace that file only
    if she has not touched it. Any other existing file is left alone, and ours gets a number.
    """
    folder.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8")
    target = None
    if ours:
        old = Path(ours[0])
        if old.parent == folder and old.exists() and _digest(old.read_bytes()) == ours[1]:
            target = old
    number = 1
    while target is None:
        name = f"{stem}.txt" if number == 1 else f"{stem} ({number}).txt"
        if not (folder / name).exists():
            target = folder / name
        number += 1
    part = target.with_name(target.name + ".part")
    part.write_bytes(data)
    os.replace(part, target)
    return target, _digest(data)
