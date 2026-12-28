"""Shenava Koochik, a 114M-parameter Persian model, through sherpa-onnx. Apache-2.0.

It comes with two decoders. The app uses the transducer: on a real lesson it dropped fewer words than CTC, and its word
times were closer to the sound (`docs/03-engines.md`). CTC can be picked in the settings, or with `local_model` in
tuning.json.

Each file says itself how its input must be normalised (`normalize_type`): the CTC one leaves it empty on purpose, the
transducer asks for "per_feature". Don't change either. The wrong one produces garbage.
"""

import os
from dataclasses import replace
from pathlib import Path

import numpy as np

from ..audio import RATE
from ..model import Word
from ..tuning import Tuning
from . import EngineError
from .package import Package

MODELS = {
    "shenava-transducer": Package(
        "the one the app needs",
        "https://huggingface.co/1saeed/sherpa-onnx-shenava-fa-115m-transducer-int8/resolve/558348a5d75cb2660519eded1ca08a8c6633bbe5/",
        {"tokens.txt": (11862, "9fdf2c0e7a00b1d6ce223a32a6e5e62a60a08767058d26c5f96021cd000ddda8"),
         "joiner.int8.onnx": (1408182, "9ee672bb5498d6665c042a6ac7730b12b3932ac5dbf4f9971af58cdebc3b4f16"),
         "decoder.int8.onnx": (3955863, "8d2a3d7be21df8b1e56f27a63638e5202e4943bb5eac6577b6a113afec944419"),
         "encoder.int8.onnx": (131090644, "7c78369fc9c6de7ed4580ea5e9c7d7dc444f8693e507bd1f1b563b91afd8bedb")}),
    "shenava": Package(
        "optional: the CTC decoder, used before",
        "https://huggingface.co/Reza2kn/Shenava-Koochik-v1.0-sherpa-onnx/resolve/8ec923790853cc3e516cbca048dfb8a5b10592d5/",
        {"tokens.txt": (12236, "8e192963f6e666dfa5721e5cbd4710bc1ef592460a45f08cefc94b2db16a6954"),
         "model.onnx": (458819249, "6a564b5541920ce1c37bbc91d22e4b3a6838648b9b327eb88997e8db1f90950d")}),
}
TOKEN_SECONDS = 0.08


def chosen(store, tuning: Tuning) -> Tuning:
    """What was picked in the settings wins over tuning.json."""
    name = store.get("local_model")
    return replace(tuning, local_model=name) if name in MODELS else tuning


def package(name: str) -> Package:
    if name not in MODELS:
        raise ValueError(f"local_model must be one of: {', '.join(MODELS)}")
    return MODELS[name]


def place(folder: Path, tuning: Tuning) -> Path:
    """Where the model in use lives, inside the data folder."""
    return folder / "models" / tuning.local_model


def installed(folder: Path, tuning: Tuning) -> bool:
    return package(tuning.local_model).installed(place(folder, tuning))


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
    def __init__(self, folder: Path, threads: int, name: str = "shenava-transducer"):
        """`folder` holds the files of the model called `name`."""
        if not package(name).installed(folder):
            raise EngineError("no_model")
        import sherpa_onnx

        # The library can't open paths with Persian letters on every Windows setup, so go there first.
        before = Path.cwd()
        os.chdir(folder)
        try:
            if name == "shenava":
                self.id = "shenava-koochik-1.0"
                self.recognizer = sherpa_onnx.OfflineRecognizer.from_nemo_ctc(
                    model="model.onnx", tokens="tokens.txt", num_threads=threads)
            else:
                self.id = "shenava-koochik-1.0-transducer"
                self.recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
                    encoder="encoder.int8.onnx", decoder="decoder.int8.onnx", joiner="joiner.int8.onnx",
                    tokens="tokens.txt", model_type="nemo_transducer", num_threads=threads)
        finally:
            os.chdir(before)

    def hear(self, samples: np.ndarray, start: float) -> list[Word]:
        stream = self.recognizer.create_stream()
        stream.accept_waveform(RATE, samples)
        self.recognizer.decode_stream(stream)
        return words_from_tokens(stream.result.tokens, stream.result.timestamps, start)
