"""The models that can write on this computer, and which one is in use."""

from dataclasses import replace
from pathlib import Path

from ..tuning import Tuning
from . import shenava, tinyasr
from .package import Package

MODELS: dict[str, Package] = {**shenava.MODELS, "tinyasr": tinyasr.PACKAGE}
TITLES = {"tinyasr": "TinyASR", "shenava-transducer": "Shenava"}  # the ones the settings offer


def offered() -> list[str]:
    """The one we recommend comes first. Shenava's CTC decoder is only for the builder, through tuning.json."""
    names = [name for name in TITLES if name != "tinyasr" or tinyasr.LIBRARY.exists()]  # a copy of the source may lack it
    return sorted(names, key=lambda name: name != Tuning().local_model)


def chosen(store, tuning: Tuning) -> Tuning:
    """What was picked in the settings wins over tuning.json. A choice we no longer offer counts as none.

    A copy of the source without TinyASR's library uses Shenava.
    """
    name = store.get("local_model")
    if name not in offered():
        name = tuning.local_model if tuning.local_model not in TITLES or tuning.local_model in offered() else offered()[0]
    return replace(tuning, local_model=name)


def package(name: str) -> Package:
    if name not in MODELS:
        raise ValueError(f"local_model must be one of: {', '.join(MODELS)}")
    return MODELS[name]


def place(folder: Path, tuning: Tuning) -> Path:
    """Where the model in use lives, inside the data folder."""
    return folder / "models" / tuning.local_model


def installed(folder: Path, tuning: Tuning) -> bool:
    return package(tuning.local_model).installed(place(folder, tuning))


def make(folder: Path, tuning: Tuning):
    where, threads = place(folder, tuning), tuning.worker_threads()
    if tuning.local_model == "tinyasr":
        return tinyasr.TinyAsr(where, threads)
    return shenava.Shenava(where, threads, tuning.local_model)
