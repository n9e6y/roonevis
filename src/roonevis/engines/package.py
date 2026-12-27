"""A model on Hugging Face: one fixed version, with the size and checksum of every file."""

import hashlib
import os
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Package:
    note: str  # for the builder. She never sees model names.
    source: str  # with the version in it, so that the files can't change under us
    files: dict[str, tuple[int, str]]  # size and SHA-256

    @property
    def size(self) -> int:
        return sum(size for size, _ in self.files.values())

    def installed(self, folder: Path) -> bool:
        return all(self._whole(folder / name) for name in self.files)

    def _whole(self, file: Path) -> bool:
        return file.exists() and file.stat().st_size == self.files[file.name][0]

    def download(self, folder: Path, on_progress: Callable[[float], None] = lambda _: None) -> None:
        """Fetch what is missing. A broken or changed download leaves nothing that looks finished."""
        folder.mkdir(parents=True, exist_ok=True)
        before = 0
        for name, (size, checksum) in self.files.items():
            target, part = folder / name, folder / (name + ".part")
            if not self._whole(target):
                digest, got = hashlib.sha256(), 0
                with urllib.request.urlopen(self.source + name, timeout=60) as reply, open(part, "wb") as out:
                    while block := reply.read(2**18):
                        out.write(block)
                        digest.update(block)
                        got += len(block)
                        on_progress(min(1.0, (before + got) / self.size))
                    out.flush()
                    os.fsync(out.fileno())  # so that a power cut can't leave an empty file under the final name
                if (got, digest.hexdigest()) != (size, checksum):
                    part.unlink()
                    raise OSError(f"{name} is not the file we expect: {got} bytes of {size}")
                os.replace(part, target)
            before += size
        on_progress(1.0)
