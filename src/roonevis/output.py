"""Paragraphs and her files."""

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


def breaks(words: list[Word], tuning: Tuning) -> list[int]:
    """The positions where paragraphs begin."""
    found, at = [], 0
    for part in paragraphs(words, tuning):
        found.append(at)
        at += len(part)
    return found


def lines(parts: list[list[Word]]) -> list[str]:
    """Each paragraph as she gets it, in every kind of file."""
    return [" ".join(fix_letters(w.text) for w in p) for p in parts if p]


def as_text(parts: list[list[Word]]) -> str:
    return "\n\n".join(lines(parts)) + "\n"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def untouched(path: Path, ours: str) -> bool:
    """Still what we wrote. `ours` is its fingerprint, or two of them if we may have been stopped between two texts."""
    return path.exists() and digest(path.read_bytes()) in ours.split()


def write(data: bytes, folder: Path, stem: str, ours: tuple[str, str] | None = None, ending: str = ".txt") -> tuple[Path, str]:
    """Write a new file and return its path and fingerprint.

    `ours` is the path and fingerprint of what we wrote for this recording before. We replace that file only
    if she has not touched it. Any other existing file is left alone, and ours gets a number.
    """
    folder.mkdir(parents=True, exist_ok=True)
    target = None
    if ours:
        old = Path(ours[0])
        if old.parent == folder and old.exists():
            if old.read_bytes() == data:  # also after a crash between writing it and noting that we did
                return old, digest(data)
            if untouched(old, ours[1]):
                target = old
    number = 1
    while target is None:
        name = f"{stem}{ending}" if number == 1 else f"{stem} ({number}){ending}"
        if not (folder / name).exists():
            target = folder / name
        number += 1
    part = target.with_name(target.name + ".part")
    part.write_bytes(data)
    os.replace(part, target)
    return target, digest(data)
