"""What the panel receives from Python."""

import json
import time

import pytest
from tones import make

from roonevis.model import Mark, Word
from roonevis.panel.api import Api, pick_out


@pytest.fixture
def api(tmp_path):
    api = Api(tmp_path, demo=True)
    api._store.set("text_folder", str(tmp_path / "texts"))
    yield api
    api._runner.finish()


def test_marked_words_and_gaps_are_shown_in_order():
    words = [Word("یک", 0, 1), Word("دو", 1, 2), Word("سه", 6, 7)]
    runs = pick_out(words, [Mark(1, 2, "unsure"), Mark(3, 5, "unwritten")])
    assert [(r["text"], r["reason"]) for r in runs] == [("یک", None), ("دو", "unsure"), ("", "unwritten"), ("سه", None)]


def test_from_drop_to_text(api, tmp_path):
    for n in range(2):
        make(tmp_path / f"درس {n}.wav", 40, seed=n)
    (tmp_path / "bad.mp3").write_bytes(b"x" * 500)
    answer = api.add([str(tmp_path)])
    assert answer["added"] == 2 and [s["name"] for s in answer["skipped"]] == ["bad.mp3"]
    assert api.add([str(tmp_path / "درس 0.wav")])["known"] == 1
    api.start("local")
    until = time.monotonic() + 40
    while any(f["state"] != "done" for f in api.state()["files"]):
        assert time.monotonic() < until
        time.sleep(0.1)
    json.dumps(api.state())
    first = api.state()["files"][0]["id"]
    text = api.transcript(first)
    json.dumps(text)
    shown = " ".join(r["text"] for p in text["paragraphs"] for r in p["runs"] if r["text"])
    saved = (tmp_path / "texts" / "درس 0.txt").read_text(encoding="utf-8")
    assert shown.split() == saved.split()
    assert text["paragraphs"]


def test_a_dead_worker_is_replaced_and_then_given_up(api, tmp_path):
    make(tmp_path / "long.wav", 1500)
    api.add([str(tmp_path / "long.wav")])
    api.start("local")
    for _ in range(3):
        time.sleep(1.2)
        api._runner.process.kill()
        api._runner.process.join()
        state = api.state()
    assert state["hold"]["kind"] == "crash" and not state["running"]


def test_wrong_input_is_refused(api):
    with pytest.raises(ValueError):
        api.start("somewhere")
    with pytest.raises(ValueError):
        api.set_cap(-1)


def test_state_is_quick_with_many_recordings(api, tmp_path):
    words = [Word("واژه", i, i + 1) for i in range(12_000)]
    for n in range(60):
        (tmp_path / f"{n}.wav").write_bytes(str(n).encode() * 100)
        id, _ = api._store.add(tmp_path / f"{n}.wav", 5400)
        api._store.finish(id, "x", words, [], [], tmp_path / "t.txt", "d")
    api.state()
    began = time.monotonic()
    api.state()
    assert time.monotonic() - began < 0.05
