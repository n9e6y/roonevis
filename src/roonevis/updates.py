"""Is there a newer version on our releases page, and fetching its setup program.

This is the one thing the app asks the internet without her click (decision 40). The question holds nothing about her,
her recordings or this computer. GitHub sees an internet address, as for any page.
"""

import http.client
import json
import os
import re
import shutil
import sys
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import __version__, system
from .engines.package import Package

ADDRESS = "https://api.github.com/repos/n9e6y/roonevis/releases/latest"
SETUP = "Roonevis-Setup.exe"


@dataclass(frozen=True)
class Update:
    version: str
    setup: Package

    def place(self, folder: Path) -> Path:
        return folder / "updates" / self.version

    def here(self, folder: Path) -> bool:
        return self.setup.installed(self.place(folder))


def _numbers(version: str) -> tuple[int, ...]:
    found = re.fullmatch(r"v?([0-9]+)\.([0-9]+)\.([0-9]+)", version)
    if not found:
        raise ValueError(f"not a version: {version[:40]}")
    return tuple(map(int, found.groups()))


def newest(now: str = __version__) -> Update | None:
    """None: she has the newest. OSError: we could not find out, or can't check what we would download."""
    address = os.environ.get("ROONEVIS_UPDATES") or ADDRESS  # another one is for trying it out
    question = urllib.request.Request(address, headers={"User-Agent": "Roonevis", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(question, timeout=20) as reply:
            release = json.load(reply)
        version = _numbers(release["tag_name"])
        if version <= _numbers(now):
            return None
        setup = next(a for a in release["assets"] if a["name"] == SETUP)
        checksum = re.fullmatch(r"sha256:([0-9a-f]{64})", setup["digest"])[1]
        source = setup["browser_download_url"].removesuffix(SETUP)
        return Update(".".join(map(str, version)), Package("", source, {SETUP: (int(setup["size"]), checksum)}))
    except (http.client.HTTPException, ValueError, LookupError, TypeError, AttributeError, StopIteration) as error:
        raise OSError(f"the releases page was not understood: {type(error).__name__}") from error


def fetch(update: Update, folder: Path, on_progress: Callable[[float], None] = lambda _: None) -> Path:
    """The setup program, only if it is exactly the file that GitHub describes."""
    update.setup.download(update.place(folder), on_progress)
    return update.place(folder) / SETUP


def clean(folder: Path) -> None:
    """The setups of versions that are installed by now."""
    for old in (folder / "updates").glob("*"):
        try:
            if _numbers(old.name) <= _numbers(__version__):
                shutil.rmtree(old, ignore_errors=True)  # one that is still running goes next time
        except ValueError:
            continue


def installs() -> bool:
    """Only the installed app on Windows can replace itself. A copy of the source is updated with git."""
    return system.WINDOWS and getattr(sys, "frozen", False)
