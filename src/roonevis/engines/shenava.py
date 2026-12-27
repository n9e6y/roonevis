"""Shenava Koochik, a 114M-parameter Persian model, through sherpa-onnx. Apache-2.0.

Its model file leaves `normalize_type` empty on purpose. Turning normalisation on produces garbage.
"""

import os
import urllib.request
from collections.abc import Callable
from pathlib import Path

import numpy as np

from ..audio import RATE
from ..model import Word
from . import EngineError

SOURCE = "https://huggingface.co/Reza2kn/Shenava-Koochik-v1.0-sherpa-onnx/resolve/main/"
FILES = ("tokens.txt", "model.onnx")
TOKEN_SECONDS = 0.08


def installed(folder: Path) -> bool:
    return all((folder / name).exists() for name in FILES)


def download(folder: Path, on_progress: Callable[[float], None] = lambda _: None) -> None:
    """Fetch the model once. A broken download leaves nothing that looks finished."""
    folder.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        target, part = folder / name, folder / (name + ".part")
        if target.exists():
            continue
        with urllib.request.urlopen(SOURCE + name, timeout=60) as reply, open(part, "wb") as out:
            total, got = int(reply.headers.get("Content-Length") or 0), 0
            while block := reply.read(2**18):
                out.write(block)
                got += len(block)
                if name == "model.onnx" and total:
                    on_progress(got / total)
        if total and got != total:
            raise OSError("the download ended early")
        os.replace(part, target)


def words_from_tokens(tokens: list[str], times: list[float], start: float) -> list[Word]:
    """Put word pieces together. A new word begins with ▁ or a space."""
    words: list[list] = []
    for token, at in zip(tokens, times):
        opens = token[:1] in ("▁", " ")
        text = token.lstrip("▁ ")
        if opens or not words:
            words.append([text, at, at + TOKEN_SECONDS])
        else:
            words[-1][0] += text
            words[-1][2] = at + TOKEN_SECONDS
    return [Word(t, start + a, start + b) for t, a, b in words if t]


class Shenava:
    id = "shenava-koochik-1.0"

    def __init__(self, folder: Path, threads: int):
        if not installed(folder):
            raise EngineError("no_model")
        import sherpa_onnx

        # The library can't open paths with Persian letters on every Windows setup, so go there first.
        before = Path.cwd()
        os.chdir(folder)
        try:
            self.recognizer = sherpa_onnx.OfflineRecognizer.from_nemo_ctc(
                model="model.onnx", tokens="tokens.txt", num_threads=threads)
        finally:
            os.chdir(before)

    def hear(self, samples: np.ndarray, start: float) -> list[Word]:
        stream = self.recognizer.create_stream()
        stream.accept_waveform(RATE, samples)
        self.recognizer.decode_stream(stream)
        return words_from_tokens(stream.result.tokens, stream.result.timestamps, start)
