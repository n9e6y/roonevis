"""Starts the worker process, and starts it again if it dies."""

import multiprocessing
import time

from . import worker
from .store import Store

CRASHES_ALLOWED = 3


class Runner:
    def __init__(self, store: Store, demo: bool = False):
        self.store, self.demo = store, demo
        self.process: multiprocessing.Process | None = None
        self.crashes = 0
        # Left over from a session that ended badly. She decides when to continue.
        self.store.set("running", False)

    def start(self, only: list[int] | None = None) -> None:
        """Work on everything that waits, or on `only` these. While work goes on already, they join it."""
        if only is not None and self.store.get("running", False):
            going = self.store.get("only")
            only = None if going is None else sorted({*going, *only})
        self.crashes = 0
        self.store.set("only", only)
        self.store.set("hold", None)
        self.store.set("running", True)
        self.watch()

    def pause(self) -> None:
        self.store.set("running", False)

    def alive(self) -> bool:
        return self.process is not None and self.process.is_alive()

    def watch(self) -> None:
        """Called every second. Makes sure that someone is working when someone should be."""
        if not self.store.get("running", False) or self.alive():
            return
        if self.process is not None and self.process.exitcode:
            self.crashes += 1
            if self.crashes >= CRASHES_ALLOWED:
                self.store.set("running", False)
                self.store.set("hold", {"kind": "crash", "engine": "local"})
                return
        self.process = multiprocessing.get_context("spawn").Process(
            target=worker.main, args=(str(self.store.folder), self.demo), daemon=False)
        self.process.start()

    def finish(self) -> None:
        """Pause and wait. Short on this computer, longer if a paid answer is on its way."""
        self.pause()
        while self.alive():
            time.sleep(0.1)
