"""TinyASR, a very small model by Telegram that also writes punctuation, on its own engine. GPL-3.0, also the model.

The engine is a library that we build from its source (`native/tinyasr`), with one function added. As its makers ship it,
a voice detector decides what is speech, and the rest is skipped without a word. `tinyasr_hear` goes around the detector,
so everything we give is heard. The detector's file is still needed: the library doesn't load without it.
"""

import ctypes
import gzip
import json
import sys
from pathlib import Path

import numpy as np

from ..audio import RATE
from ..model import Word
from . import EngineError
from .package import Package

LIBRARY = Path(__file__).parent / "lib" / {"win32": "tinyasr.dll", "darwin": "libtinyasr.dylib"}.get(sys.platform, "libtinyasr.so")
MODEL, DETECTOR = "fa.tzf.gz", "silero_vad.onnx.gz"
PACKAGE = Package(
    "smaller, writes punctuation",
    "https://huggingface.co/TelegramMessenger/TinyASR/resolve/fd84d0d9d53869464859e521b7e783ddae89f056/models/",
    {DETECTOR: (1936861, "4f4fd094f7d05a852d037c5c190c91fd2c0b87047f4f788da63ad7322e7fbc13"),
     MODEL: (35815690, "88dce8f9af55e337f325834222808017fe5764a35e5a8ac52375b4779808e71f")})
BEAM = 4  # its makers' own choice. 1 is a little faster and lost nothing, but had more wrong letters.

_FLOATS, _TEXT, _SIZE = ctypes.POINTER(ctypes.c_float), ctypes.c_char_p, ctypes.c_size_t
_CALLS = {  # name: (what it returns, what it takes)
    "tinyasr_load": (ctypes.c_void_p, [_TEXT, _SIZE, _TEXT, _SIZE, _TEXT, _SIZE]),
    "tinyasr_set_threads": (None, [ctypes.c_void_p, ctypes.c_uint32]),
    "tinyasr_file_new": (ctypes.c_void_p, [ctypes.c_void_p, _TEXT, ctypes.c_uint32, _TEXT, _SIZE]),
    "tinyasr_hear": (_TEXT, [ctypes.c_void_p, _FLOATS, _SIZE, ctypes.c_uint32]),
    "tinyasr_file_free": (None, [ctypes.c_void_p]),
    "tinyasr_free": (None, [ctypes.c_void_p]),
}


def words_from_answer(answer: bytes, start: float, seconds: float) -> list[Word]:
    """Its times can lie a little outside the sound: it moves them back by a fixed delay, and hears silence after the end."""
    def inside(at: float) -> float:
        return start + min(max(at, 0.0), seconds)

    return [Word(w["text"], inside(w["start"]), inside(w["end"])) for w in json.loads(answer)]


class TinyAsr:
    id = "tinyasr-fa-2026-12"

    def __init__(self, folder: Path, threads: int):
        self._models = self._hearing = None
        if not LIBRARY.exists() or not PACKAGE.installed(folder):
            raise EngineError("no_model")
        self._library = ctypes.CDLL(str(LIBRARY))
        for name, (gives, takes) in _CALLS.items():
            call = getattr(self._library, name)
            call.restype, call.argtypes = gives, takes
        why = ctypes.create_string_buffer(512)
        # Python reads the files, so Persian letters in the path are no problem.
        model, detector = (gzip.decompress((folder / name).read_bytes()) for name in (MODEL, DETECTOR))
        self._models = self._library.tinyasr_load(model, len(model), detector, len(detector), why, len(why))
        if self._models:
            self._library.tinyasr_set_threads(self._models, threads)
            self._hearing = self._library.tinyasr_file_new(self._models, b"fa", BEAM, why, len(why))
        if not self._hearing:
            raise RuntimeError(f"tinyasr: {why.value.decode(errors='replace')}")

    def __del__(self):
        if self._hearing:
            self._library.tinyasr_file_free(self._hearing)
        if self._models:
            self._library.tinyasr_free(self._models)

    def hear(self, samples: np.ndarray, start: float) -> list[Word]:
        samples = np.ascontiguousarray(samples, np.float32)
        answer = self._library.tinyasr_hear(self._hearing, samples.ctypes.data_as(_FLOATS), len(samples), BEAM)
        if answer is None:
            raise RuntimeError("tinyasr gave no answer")  # never take this for silence
        return words_from_answer(answer, start, len(samples) / RATE)
