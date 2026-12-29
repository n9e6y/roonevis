"""TinyASR. What it writes is tested only where its library and model are: on the builder's computer, and by
.github/workflows/installer.yml. Everything around it is tested everywhere."""

import json
import os
from pathlib import Path

import numpy as np
import pytest

from roonevis.audio import RATE
from roonevis.engines import EngineError, make, models, tinyasr
from roonevis.store import Store
from roonevis.tuning import Tuning

MINE = Tuning(local_model="tinyasr", threads=2)
HOME = Path(os.environ.get("ROONEVIS_HOME") or Path(__file__).parents[1] / "models" / "home")
real = pytest.mark.skipif(not (tinyasr.LIBRARY.exists() and models.installed(HOME, MINE)), reason="no library or no model here")


def test_times_stay_inside_the_sound():
    answer = json.dumps([{"text": "خب،", "start": -0.2, "end": 0.1}, {"text": "سلام.", "start": 1.9, "end": 2.4}]).encode()
    words = tinyasr.words_from_answer(answer, 10.0, 2.0)
    assert [(w.text, w.start, w.end) for w in words] == [("خب،", 10.0, 10.1), ("سلام.", 11.9, 12.0)]


def test_a_missing_model_or_library_is_explained(tmp_path, monkeypatch):
    for library in (Path(__file__), tmp_path / "none"):
        monkeypatch.setattr(tinyasr, "LIBRARY", library)
        with pytest.raises(EngineError) as error:
            make("local", tmp_path, MINE)
        assert error.value.kind == "no_model"


def test_only_what_works_here_is_offered(tmp_path, monkeypatch):
    store = Store(tmp_path)
    store.set("local_model", "tinyasr")
    monkeypatch.setattr(tinyasr, "LIBRARY", Path(__file__))
    assert models.offered() == ["tinyasr", "shenava-transducer"], "the recommended one first"
    assert models.chosen(store, Tuning()).local_model == "tinyasr"
    store.set("local_model", "shenava-transducer")
    assert models.chosen(store, Tuning()).local_model == "shenava-transducer", "her choice wins"
    store.set("local_model", None)
    monkeypatch.setattr(tinyasr, "LIBRARY", tmp_path / "none")
    assert models.offered() == ["shenava-transducer"]
    assert models.chosen(store, Tuning()).local_model == "shenava-transducer"
    assert models.chosen(store, Tuning(local_model="shenava")).local_model == "shenava", "the builder's own, from tuning.json"
    store.set("local_model", "shenava")  # an earlier version offered it
    assert models.chosen(store, Tuning()).local_model == "shenava-transducer"


@real
def test_the_real_one_survives_any_sound():
    engine = make("local", HOME, MINE)
    noise = np.random.default_rng(0).normal(0, 0.05, 20 * RATE).astype(np.float32)
    for sound in (noise, noise[:0], noise[:1], noise[:200], np.zeros(20 * RATE, np.float32), np.sign(noise), noise[::2]):
        assert all(5.0 <= w.start <= w.end <= 5.0 + len(sound) / RATE for w in engine.hear(sound, 5.0))
    assert engine.hear(np.zeros(20 * RATE, np.float32), 0.0) == []
