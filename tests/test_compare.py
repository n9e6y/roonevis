"""The builder's window for comparing models. No model runs here."""

import json
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "bench"))
import compare  # noqa: E402
import local_models  # noqa: E402


def kinds(runs):
    return [(r["text"], r["kind"]) for r in runs]


def test_a_word_only_one_model_wrote_is_marked():
    a, b, c = compare.compare(["سلام پمای خوب", "سلام پارمای خوب", "سلام پارمای خوب"])
    assert ("پمای", "own") in kinds(a) and ("پارمای", "lacks") in kinds(a)
    assert [k for _, k in kinds(b)] == [k for _, k in kinds(c)] == ["same"] * 3


def test_a_dropped_word_is_shown_where_it_belongs():
    a, *_ = compare.compare(["پیدا می", "پیدا می کنه", "پیدا می کنه"])
    assert kinds(a) == [("پیدا", "same"), ("می", "same"), ("کنه", "lacks")]


def test_spacing_and_punctuation_are_not_disagreements():
    for runs in compare.compare(["می کنه خب.", "می‌کنه خب", "میکنه ، خب"]):
        assert {k for _, k in kinds(runs)} == {"same"}


def test_every_written_word_is_shown_once_and_in_order():
    texts = ["یک دو دو سه", "یک دو چهار", "", "پنج یک دو سه سه"]
    for text, runs in zip(texts, compare.compare(texts)):
        assert [t for t, k in kinds(runs) if k != "lacks"] == text.split()


def test_words_in_silence_are_marked():
    assert kinds(compare.compare(["به", "", ""])[0]) == [("به", "own")]


FAKE = """
import json, sys, time
sys.path.insert(0, {bench!r})
import local_models
from pathlib import Path
local_models.HYPS = Path({hyps!r})
source, name = Path(sys.argv[1]), sys.argv[2]
print("a library says hello", flush=True)
if name == "nano":
    sys.exit("no memory")
def make():
    def hear(sound):
        if name == "nava": time.sleep(0.5)
        return name if sound else ""
    return hear
local_models.MODELS[name] = local_models.Model(name, "", make, Path(), None)
local_models.run(name, source, (30.0, [(0.0, 10.0), (10.0, 20.0), (20.0, 30.0)], [1, 0, 1]), lambda n: print(json.dumps(n), flush=True))
"""


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setattr(local_models, "HYPS", tmp_path / "hyps")
    monkeypatch.setattr(local_models.Model, "installed", lambda self: True)
    (tmp_path / "audio").mkdir()
    (tmp_path / "audio" / "درس.wav").write_bytes(b"x")
    fake = tmp_path / "fake.py"
    fake.write_text(FAKE.format(bench=str(Path(compare.__file__).parent), hyps=str(tmp_path / "hyps")), encoding="utf-8")
    window = compare.Compare(tmp_path / "audio", (sys.executable, str(fake)))
    yield window
    window.stop()


def wait(until, seconds=20):
    end = time.monotonic() + seconds
    while not until():
        assert time.monotonic() < end
        time.sleep(0.02)


def test_models_run_in_turn_and_one_failure_does_not_stop_the_rest(window):
    window.run("درس.wav", ["shenava", "nano", "shenava2"])
    wait(lambda: not window.state()["running"])
    table = window.table("درس.wav", ["shenava", "nano", "shenava2"])
    json.dumps(table)
    assert [c["state"] for c in table["columns"]] == ["ready", "none", "ready"]
    assert table["columns"][1]["error"] == "no memory"
    assert [(r["start"], r["end"], r["wrote"]) for r in table["rows"]] == [(0, 10, 2), (10, 20, 0), (20, 30, 2)]


def test_stopping_keeps_the_earlier_result(window):
    window.run("درس.wav", ["nava"])
    wait(lambda: not window.state()["running"])
    window.run("درس.wav", ["nava"])
    wait(lambda: window.state()["heard"] == 1)
    assert window.table("درس.wav", ["nava"])["columns"][0]["state"] == "live"
    window.stop()
    wait(lambda: not window.state()["running"])
    column = window.table("درس.wav", ["nava"])["columns"][0]
    assert column["state"] == "ready" and column["error"] is None and column["words"] == 2


def test_a_result_for_a_changed_recording_is_not_shown(window):
    window.run("درس.wav", ["shenava"])
    wait(lambda: not window.state()["running"])
    (window._folder / "درس.wav").write_bytes(b"another recording")
    assert window.table("درس.wav", ["shenava"])["columns"][0]["state"] == "none"
