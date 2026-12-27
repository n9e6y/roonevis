"""Kill the worker at random moments. The text must not differ from an undisturbed run."""

import multiprocessing
import random
import time

from tones import ToneEngine, make

from roonevis import audio
from roonevis.model import Word
from roonevis.store import Store
from roonevis.worker import Worker


def slow_worker(folder):
    Worker(folder, make=lambda *_: ToneEngine(lambda: time.sleep(0.08))).run()


def test_killed_again_and_again(tmp_path):
    words = make(tmp_path / "lesson.wav", 900, seed=5)
    store = Store(tmp_path)
    store.set("text_folder", str(tmp_path / "texts"))
    id, _ = store.add(tmp_path / "lesson.wav", audio.probe(tmp_path / "lesson.wav"))
    rng, kills = random.Random(2), 0
    context = multiprocessing.get_context("spawn")
    for _ in range(60):
        store.set("running", True)
        process = context.Process(target=slow_worker, args=(tmp_path,))
        process.start()
        process.join(rng.uniform(0.3, 1.1) if kills < 10 else 60)
        if process.is_alive():
            process.kill()
            process.join()
            kills += 1
        if store.file(id)["state"] == "done":
            break
    assert kills >= 5, "the test must really have interrupted the work"
    assert store.file(id)["state"] == "done"
    assert [w.text for w in store.result(id)[0]] == words
    assert len(list((tmp_path / "texts").glob("*.txt"))) == 1
    assert not list((tmp_path / "temporary").iterdir()), "temporary files must be gone"


def test_pause_keeps_finished_pieces(tmp_path):
    make(tmp_path / "lesson.wav", 200)
    worker = Worker(tmp_path, make=lambda *_: ToneEngine(count))
    id, _ = worker.store.add(tmp_path / "lesson.wav", 200)
    worker.store.set("running", True)
    heard = []

    def pause_after_three():
        heard.append(1)
        if len(heard) == 3:
            worker._stop = True

    worker.make = lambda *_: ToneEngine(pause_after_three)
    worker.run()
    store = Store(tmp_path)
    assert store.file(id)["state"] == "waiting"
    assert sum(p["words"] is not None for p in store.pieces(id)) == 3
    # A half-written recording does not change engine.
    assert store.choose_engine("online") == 0


def test_a_text_never_mixes_two_models(tmp_path):
    """Half written, then the app gets another local model. Also with a database from before pieces said who heard them."""
    words = make(tmp_path / "lesson.wav", 60)
    store = Store(tmp_path)
    store.set("text_folder", str(tmp_path / "texts"))
    id, _ = store.add(tmp_path / "lesson.wav", 60)
    store.save_plan(id, [(0.0, 15.0), (15.0, 30.0), (30.0, 45.0), (45.0, 60.0)])
    store.save_piece(id, 0, [Word("دیگری", 0.0, 1.0)], 0.25)
    store.db.execute("ALTER TABLE pieces DROP COLUMN engine")
    store.close()
    worker = Worker(tmp_path, make=lambda *_: ToneEngine())
    worker.store.set("running", True)
    worker.run()
    assert [w.text for w in Store(tmp_path).result(id)[0]] == words


def count():
    pass
