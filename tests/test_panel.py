"""What the panel receives from Python."""

import json
import time

import numpy as np
import pytest
from tones import make

from roonevis import audio, output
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


def test_the_language_is_remembered_and_persian_comes_first(api, tmp_path):
    assert api.state()["language"] == "fa"
    api.set_language("en")
    assert Api(tmp_path, demo=True).state()["language"] == "en"
    with pytest.raises(ValueError):
        api.set_language("de")


def test_the_folder_opens_only_when_it_exists(api, tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr("roonevis.system.open_file", opened.append)
    assert not api.open_folder() and not opened
    (tmp_path / "texts").mkdir()
    assert api.open_folder() and opened == [tmp_path / "texts"]


def test_wrong_input_is_refused(api):
    with pytest.raises(ValueError):
        api.start("somewhere")
    with pytest.raises(ValueError):
        api.set_place("somewhere")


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


def test_a_failed_recording_gets_another_chance_but_never_online_by_itself(api, tmp_path):
    make(tmp_path / "a.wav", 40)
    api.add([str(tmp_path / "a.wav")])
    id = api.state()["files"][0]["id"]
    api._store.update(id, state="failed", error="rejected", engine="online")
    api.retry(id)
    file = api.state()["files"][0]
    assert (file["state"], file["engine"], file["error"]) == ("waiting", "local", None)
    assert not api.state()["running"]  # she still chooses where, and starts it
    api._store.update(id, state="done")
    api.retry(id)
    assert api.state()["files"][0]["state"] == "done"


def test_the_download_can_be_stopped_and_leaves_no_half_file(api, tmp_path, monkeypatch):
    from roonevis.panel import api as panel

    def slow(folder, on_progress):
        folder.mkdir(parents=True)
        (folder / "model.onnx.part").write_bytes(b"x")
        for n in range(500):
            on_progress(n / 500)
            time.sleep(0.01)

    monkeypatch.setattr(panel.models.Package, "download", lambda self, *given: slow(*given))
    api.get_model()
    time.sleep(0.1)
    api.stop_model()
    until = time.monotonic() + 3
    while api.state()["local"]["download"] is not None:
        assert time.monotonic() < until
        time.sleep(0.02)
    assert not api.state()["local"]["download_failed"]  # she stopped it. That isn't a failure.
    assert not list((tmp_path / "models" / api._tuning.local_model).iterdir())


def test_the_speed_of_another_model_is_forgotten(api, tmp_path):
    api._store.set("speed", 12.0)
    assert Api(tmp_path, demo=True)._store.get("speed") == 12.0
    (tmp_path / "tuning.json").write_text('{"local_model": "shenava"}')
    assert Api(tmp_path, demo=True)._store.get("speed") is None
    (tmp_path / "tuning.json").write_text('{"local_model": "whisper"}')
    with pytest.raises(ValueError):
        Api(tmp_path, demo=True)


def test_the_last_sentences_stay_while_paused(api, tmp_path):
    make(tmp_path / "a.wav", 40)
    api.add([str(tmp_path / "a.wav")])
    id = api.state()["files"][0]["id"]
    assert api.state()["recent"] == ""
    api._store.save_plan(id, [(0, 20), (20, 40)])
    api._store.save_piece(id, 0, [Word("سلام", 1, 2), Word("بچه‌ها", 2, 3)], 0.5)
    assert api.state()["files"][0]["state"] == "waiting" and api.state()["recent"] == "سلام بچه‌ها"


def test_the_drawing_shows_where_it_is_loud(tmp_path):
    make(tmp_path / "a.wav", 2 * audio.POINTS, pauses=0, silence=(32, 64))
    loud = audio.shape(audio.loudness_of(tmp_path / "a.wav"))  # a point is two seconds
    assert len(loud) == audio.POINTS and all(0 <= v <= 1 for v in loud)
    assert min(loud[1:15] + loud[33:47]) > 0.7 and max(loud[17:31]) < 0.1
    audio.decode(tmp_path / "a.wav", tmp_path / "a.pcm")
    assert np.allclose(audio.loudness_of(tmp_path / "a.wav"), audio.loudness(tmp_path / "a.pcm"), atol=0.01)


def test_the_drawing_of_strange_recordings():
    silent, short = np.full(6000, -100.0), np.array([-20.0, -100.0])
    assert max(audio.shape(silent)) < 0.1, "silence is not blown up"
    assert len(audio.shape(short)) == audio.POINTS and audio.shape(short)[0] == 1 and audio.shape(short)[-1] < 0.1
    assert audio.shape(np.array([])) == [0.0] * audio.POINTS
    bang = np.full(6000, -30.0)
    bang[3000:3010] = 0
    assert np.median(audio.shape(bang)) > 0.9, "one bang doesn't flatten the rest"


def test_the_drawing_is_kept_and_an_older_text_gets_one(api, tmp_path):
    make(tmp_path / "a.wav", 40, silence=(10, 30))
    api.add([str(tmp_path / "a.wav")])
    api.start("local")
    until = time.monotonic() + 40
    while api.state()["files"][0]["state"] != "done":
        assert time.monotonic() < until
        time.sleep(0.1)
    id = api.state()["files"][0]["id"]
    kept = api.transcript(id)["loud"]
    assert len(kept) == audio.POINTS
    api._store.db.execute("DELETE FROM shapes")  # as after the update from 0.5.0
    assert api.transcript(id)["loud"] is None
    assert np.allclose(api.loudness(id), kept, atol=0.01)
    assert api.transcript(id)["loud"] == api.loudness(id)
    api._store.db.execute("DELETE FROM shapes")
    (tmp_path / "a.wav").write_bytes(b"x" * 500)
    assert api.loudness(id) is None
    (tmp_path / "a.wav").unlink()
    assert api.loudness(id) is None


def test_every_shown_word_has_its_time():
    words = [Word("یک", 0, 1), Word("دو سه", 1, 2), Word("چهار", 6, 7)]
    runs = pick_out(words, [Mark(1, 2, "unsure"), Mark(3, 5, "unwritten")])
    assert [r["times"] for r in runs] == [[0], [1, 1.5], [], [6]]
    assert all(len(r["times"]) == len(r["text"].split()) for r in runs)


def test_words_keep_their_times_after_a_correction(api, tmp_path):
    make(tmp_path / "a.wav", 5)
    id, _ = api._store.add(tmp_path / "a.wav", 5)
    words = [Word(t, i, i + 0.5) for i, t in enumerate("یک دو سه چهار".split())]
    (tmp_path / "texts").mkdir()
    path, digest = output.write(b"x", tmp_path / "texts", "a")
    api._store.finish(id, "x", words, [], [], path, digest)
    run = api.edit(id, 0, "یک دو تازه تازه سه چهار")["text"]["paragraphs"][0]["runs"][0]
    said = dict(zip(run["text"].split(), run["times"], strict=True))
    assert said["دو"] == 1 and said["سه"] == 2 and said["چهار"] == 3 and 1 < said["تازه"] <= 2


def test_the_text_follows_the_sound_until_she_turns_it_off(api, tmp_path):
    assert api.state()["follow"] is True
    api.set_follow(False)
    assert Api(tmp_path, demo=True).state()["follow"] is False
