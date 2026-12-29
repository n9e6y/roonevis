"""Two kinds of engine, two small contracts.

A local engine hears one short piece at a time. The pipeline cuts, saves and joins.
An online engine takes a recording, or a long part of one, and returns everything at once.

To add one, write a class that fits a contract and name it in `make`. See `.claude/skills/add-engine`.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Protocol

import numpy as np

from .. import system
from ..model import Word
from ..tuning import Tuning


class EngineError(Exception):
    """`kind` decides what she sees. `charged` is False only when we are sure that nothing was charged.

    Kinds: "no_model", "no_key", "bad_key", "no_credit", "offline", "busy", "rejected", "lost_reply"
    """

    def __init__(self, kind: str, charged: bool = False, detail: str = "", reply: str | None = None):
        super().__init__(f"{kind}: {detail}" if detail else kind)
        self.kind = kind
        self.charged = charged
        self.reply = reply  # what came back, if it was no answer we can use. Never in `detail`: that goes into the log.


class LocalEngine(Protocol):
    id: str

    def hear(self, samples: np.ndarray, start: float) -> list[Word]:
        """`samples` is mono 16 kHz. `start` is where it begins. Word times count from the start of the recording."""


class OnlineEngine(Protocol):
    id: str
    dollars_per_hour: float
    takes_long: bool  # False: the worker sends a long recording in parts

    def send(self, audio: Path, on_sent: Callable[[], None], stop: Callable[[], bool]) -> str:
        """Upload, call `on_sent` once the last byte has left, and return the raw answer."""

    def read(self, reply: str) -> list[Word]: ...

    def credit(self) -> dict | None:
        """{"left", "used"} in dollars, each None if unknown. None: this service doesn't tell us. Sends no sound."""


SERVICES = ("elevenlabs", "openrouter")  # one key at a time. If there are two, the first is used.


def service() -> str | None:
    """Whose key we have."""
    return next((name for name in SERVICES if system.read_key(name)), None)


def save_key(key: str) -> None:
    ours = "openrouter" if key.startswith("sk-or-") else "elevenlabs"
    system.save_key(ours, key)
    for other in SERVICES:
        if other != ours and system.read_key(other):
            system.forget_key(other)


def forget_key() -> None:
    for name in SERVICES:
        system.forget_key(name)


def make(choice: str, folder: Path, tuning: Tuning, demo: bool = False):
    if demo:
        from .demo import DemoLocal, DemoOnline

        return DemoLocal() if choice == "local" else DemoOnline()
    if choice == "local":
        from . import shenava

        return shenava.Shenava(shenava.place(folder, tuning), tuning.worker_threads(), tuning.local_model)
    from .openrouter import OpenRouter
    from .scribe import Scribe

    return OpenRouter() if service() == "openrouter" else Scribe()
