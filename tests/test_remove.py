"""Taking a recording off the list. What we know about it must never end up in another one, or be paid for again."""

import threading

import pytest
from tones import ToneEngine, make

from roonevis.audio import Stopped
from roonevis.model import Word
from roonevis.worker import Worker


class Broken:
    id = "broken"

    def hear(self, samples, start):
        raise RuntimeError("our own mistake")


class Paid:
    """Answers with a number, so that we can see which upload a text came from."""

    id = "paid"
    dollars_per_hour = 0.20
    takes_long = True

    def __init__(self):
        self.uploads = 0

    def send(self, audio, on_sent, stop):
        self.uploads += 1
        on_sent()
        return f"upload{self.uploads}"

    def credit(self):
        return None

    def read(self, reply):
        return [Word(reply, 0.0, 1.0)]


@pytest.fixture
def two(tmp_path):
    return [make(tmp_path / f"{name}.wav", 30, seed=seed) for seed, name in enumerate("ab")]


def paid_but_not_written(tmp_path, engine):
    """The answer has arrived, but the text folder is gone."""
    worker = Worker(tmp_path, make=lambda *_: engine)
    (tmp_path / "file").write_text("not a folder")
    worker.store.set("text_folder", str(tmp_path / "file" / "texts"))
    worker.store.set("running", True)
    id, _ = worker.store.add(tmp_path / "a.wav", 30)
    worker.store.choose_engine("online")
    with pytest.raises(Stopped):
        worker.one(worker.store.file(id))
    assert worker.store.remove(id)
    worker.store.set("text_folder", str(tmp_path / "texts"))
    worker.store.set("running", True)
    return worker, id


def texts(worker, id):
    return [w.text for w in worker.store.result(id)[0]]


def test_the_next_recording_does_not_inherit_the_sound(tmp_path, two):
    worker = Worker(tmp_path, make=lambda *_: Broken())
    worker.store.set("text_folder", str(tmp_path / "texts"))
    worker.store.set("running", True)
    first, _ = worker.store.add(tmp_path / "a.wav", 30)
    worker.one(worker.store.file(first))
    assert worker.store.file(first)["state"] == "failed"
    assert worker.store.remove(first) and not worker.store.files()

    second, _ = worker.store.add(tmp_path / "b.wav", 30)
    worker.ready = {"local": ToneEngine()}
    worker.one(worker.store.file(second))
    assert texts(worker, second) == two[1]


def test_the_next_recording_does_not_inherit_the_answer(tmp_path, two):
    engine = Paid()
    worker, _ = paid_but_not_written(tmp_path, engine)
    second, _ = worker.store.add(tmp_path / "b.wav", 30)
    worker.store.choose_engine("online")
    worker.one(worker.store.file(second))
    assert texts(worker, second) == ["upload2"]


def test_a_removed_recording_that_returns_is_not_paid_again(tmp_path, two):
    engine = Paid()
    worker, first = paid_but_not_written(tmp_path, engine)
    again, new = worker.store.add(tmp_path / "a.wav", 30)
    assert new, "it was not on her list, so don't tell her that it was"
    worker.store.choose_engine("online")
    worker.one(worker.store.file(again))
    assert texts(worker, again) == ["upload1"] and engine.uploads == 1


def test_a_removed_recording_that_returns_needs_a_new_choice(tmp_path, two):
    """She chose online for it once. That was for that run."""
    worker = Worker(tmp_path)
    id, _ = worker.store.add(tmp_path / "a.wav", 30)
    worker.store.choose_engine("online")
    worker.store.remove(id)
    assert worker.store.next_waiting() is None
    worker.store.choose_engine("online")  # for the others, while this one is off the list
    again, _ = worker.store.add(tmp_path / "a.wav", 30)
    assert worker.store.file(again)["engine"] == "local"


def test_a_removed_recording_that_returns_starts_afresh(tmp_path, two):
    """Partly written on this computer, then removed. It may go online now, under the name it has now."""
    store = Worker(tmp_path).store
    id, _ = store.add(tmp_path / "a.wav", 30)
    store.save_plan(id, [(0.0, 15.0), (15.0, 30.0)])
    store.save_piece(id, 0, [Word("نیمه", 0.0, 1.0)], 0.5)
    store.update(id, state="failed", error="internal")
    assert store.remove(id)

    (tmp_path / "a.wav").rename(tmp_path / "درس ۵.wav")
    again, _ = store.add(tmp_path / "درس ۵.wav", 30)
    file = store.file(again)
    assert (file["name"], file["progress"], file["state"]) == ("درس ۵", 0, "waiting")
    assert store.choose_engine("online") == 1


def test_adding_a_failed_recording_again_does_not_send_it(tmp_path, two):
    """It failed online and is still on her list. Dropping it again is not a choice for online."""
    store = Worker(tmp_path).store
    id, _ = store.add(tmp_path / "a.wav", 30)
    store.choose_engine("online")
    store.update(id, state="failed", error="rejected")
    store.add(tmp_path / "a.wav", 30)
    assert (store.file(id)["state"], store.file(id)["engine"]) == ("waiting", "local")


def test_a_refused_removal_deletes_nothing(tmp_path, two):
    """She clicks on a recording that has just begun, while other parts of the panel use the same connection."""
    store = Worker(tmp_path).store
    busy, _ = store.add(tmp_path / "a.wav", 30)
    store.save_plan(busy, [(0.0, 30.0)])
    store.save_piece(busy, 0, [Word("مهم", 0.0, 1.0)], 0.5)
    store.update(busy, state="writing")
    errors, done = [], threading.Event()

    def others():
        while not done.is_set():
            store.set("speed", 1.0)

    def click():
        try:
            for _ in range(1500):
                assert not store.remove(busy)
        except Exception as error:
            errors.append(error)

    writers, clicks = ([threading.Thread(target=work) for _ in range(2)] for work in (others, click))
    for thread in writers + clicks:
        thread.start()
    for thread in clicks:
        thread.join()
    done.set()
    for thread in writers:
        thread.join()
    assert not errors
    assert store.last_heard(busy) is not None and not store.file(busy)["hidden"]
