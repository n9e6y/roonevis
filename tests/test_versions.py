"""One recording with two texts: from this computer and from online. Neither may lose a correction, or cost twice."""

import json
import sqlite3

import pytest
from tones import ToneEngine, make

from roonevis.engines import EngineError
from roonevis.model import Word
from roonevis.panel.api import Api
from roonevis.store import Store
from roonevis.worker import Worker


class Online:
    id = "online"
    dollars_per_hour = 0.20
    takes_long = True

    def __init__(self):
        self.uploads, self.trouble = 0, None

    def credit(self):
        return None

    def send(self, audio, on_sent, stop):
        if self.trouble and not self.trouble.charged:
            raise self.trouble
        on_sent()
        self.uploads += 1  # the last bytes leave after the mark, like in the real one
        if self.trouble:
            raise self.trouble
        return "متن آنلاین است"

    def read(self, reply):
        return [Word(w, i, i + 0.9, 0.2 if i == 1 else 0.9) for i, w in enumerate(reply.split())]


class Desk:
    def __init__(self, folder, monkeypatch):
        self.said = make(folder / "a.wav", 30)
        self.home, self.source, self.online = folder, folder / "a.wav", Online()
        self.api = Api(folder)
        self.store = self.api._store
        monkeypatch.setattr(self.api._runner, "watch", lambda: None)  # `work` is the worker
        self.store.set("text_folder", str(folder / "texts"))
        self.api.add([str(self.source)])
        self.id = self.store.files()[0]["id"]
        self.api.start("local")
        self.work()

    def work(self):
        self.store.set("running", True)
        Worker(self.home, make=lambda choice, *_: self.online if choice == "online" else ToneEngine()).run()
        return self.store.file(self.id)["state"]

    def another(self, name, seed):
        """One more recording that waits to go online."""
        make(self.home / f"{name}.wav", 20, seed=seed)
        self.api.add([str(self.home / f"{name}.wav")])
        id = self.store.files()[-1]["id"]
        self.store.update(id, engine="online")
        return id

    @property
    def text(self):
        return (self.home / "texts" / "a.txt").read_text(encoding="utf-8").split()

    def shown(self):
        return " ".join(r["text"] for p in self.api.transcript(self.id)["paragraphs"] for r in p["runs"]).split()


@pytest.fixture
def desk(tmp_path, monkeypatch):
    return Desk(tmp_path, monkeypatch)


def test_both_texts_stay_with_their_own_corrections(desk):
    api, id = desk.api, desk.id
    assert (api.transcript(id)["place"], api.transcript(id)["others"]) == ("local", [])
    api.edit(id, 0, "درست شده")
    assert api.write_again(id, "online") and desk.work() == "done"
    assert desk.text == desk.shown() == ["متن", "آنلاین", "است"]
    assert (api.transcript(id)["place"], api.transcript(id)["others"]) == ("online", ["local"])
    mark = next(m for m in desk.store.result(id)[1] if m.reason == "unsure")
    all_marks = desk.store.file(id)["marks"]
    api.heard(id, mark.start)
    api.edit(id, 0, "متن آنلاین بود")
    left = desk.store.file(id)["marks"]
    assert left < all_marks

    here = api.switch_text(id, "local")
    assert here["text"]["edited"] and here["other"] is None and here["text"]["place"] == "local"
    assert desk.text[:2] == desk.shown()[:2] == ["درست", "شده"]
    assert desk.store.edits(id)[1] == {0: "درست شده"} and not desk.store.heard(id)
    assert [w.text for w in desk.store.result(id)[0]] == desk.said, "the engine's words are untouched"

    there = api.switch_text(id, "online")
    assert desk.text == desk.shown() == ["متن", "آنلاین", "بود"] and there["text"]["edited"]
    assert desk.store.heard(id) == {mark.start} and desk.store.file(id)["marks"] == left
    assert desk.online.uploads == 1, "switching sends nothing"
    assert not api.write_again(id, "local") and not api.write_again(id, "online"), "both are there"
    assert len(list((desk.home / "texts").iterdir())) == 1


def test_a_text_she_changed_outside_the_app_is_never_replaced(desk):
    file = desk.home / "texts" / "a.txt"
    file.write_text("به دست خودش", encoding="utf-8")
    desk.api.write_again(desk.id, "online")
    desk.work()
    assert file.read_text(encoding="utf-8") == "به دست خودش"
    assert (desk.home / "texts" / "a (2).txt").exists() or len(list((desk.home / "texts").iterdir())) == 2


def test_no_correction_can_land_in_the_wrong_text(desk):
    """The page is still open while the other text is being written."""
    desk.api.write_again(desk.id, "online")
    assert desk.api.transcript(desk.id) is None
    with pytest.raises(ValueError):
        desk.api.edit(desk.id, 0, "دیر رسید")
    with pytest.raises(ValueError):
        desk.api.switch_text(desk.id, "local")
    desk.work()
    assert desk.text == ["متن", "آنلاین", "است"] and desk.store.edits(desk.id) is None


@pytest.mark.parametrize("way", ["remove", "retry", "start here", "add"])
def test_calling_it_off_brings_back_the_text_she_has(desk, way):
    api, id = desk.api, desk.id
    api.edit(id, 0, "درست شده")
    api.write_again(id, "online")
    api.pause()
    if way in ("retry", "add"):
        desk.online.trouble = EngineError("rejected")
        assert desk.work() == "failed" and api.state()["files"][0]["again"]
    {"remove": lambda: api.remove(id), "retry": lambda: api.retry(id), "start here": lambda: api.start("local"),
     "add": lambda: api.add([str(desk.source)])}[way]()
    file = api.state()["files"][0]
    assert (file["state"], file["engine"], file["progress"], file["again"]) == ("done", "local", 1, False)
    assert desk.shown()[:2] == ["درست", "شده"] and desk.text[:2] == ["درست", "شده"]


def test_a_lost_answer_the_second_time_asks_first(desk):
    api, id = desk.api, desk.id
    desk.online.trouble = EngineError("lost_reply", charged=True)
    api.write_again(id, "online")
    assert desk.work() == "unknown" and desk.online.uploads == 1
    api.settle(id, "local")
    assert desk.store.file(id)["state"] == "done" and desk.shown() == desk.said, "she has that text already"
    api.write_again(id, "online")
    assert desk.store.file(id)["state"] == "unknown", "it may be paid for, so she is asked again"
    assert desk.work() == "unknown" and desk.online.uploads == 1
    desk.online.trouble = None
    api.settle(id, "online")
    assert desk.work() == "done" and desk.online.uploads == 2


def test_the_others_going_online_do_not_take_one_along(desk, tmp_path):
    """It has its online text, and the one from this computer is being written. She sends the rest online."""
    api = desk.api
    make(tmp_path / "b.wav", 20, seed=1)
    api.add([str(tmp_path / "b.wav")])
    second = desk.store.files()[1]["id"]
    api.start("online")
    desk.work()
    assert desk.online.uploads == 1 and api.transcript(second)["place"] == "online"
    make(tmp_path / "c.wav", 20, seed=2)
    api.add([str(tmp_path / "c.wav")])
    api.write_again(second, "local")
    api.start("online")
    assert desk.store.file(second)["engine"] == "local"
    desk.work()
    assert api.transcript(second)["place"] == "local" and desk.online.uploads == 2
    assert api.switch_text(second, "online")["text"]["place"] == "online"


def test_killed_while_the_second_text_is_saved(desk, monkeypatch):
    """After any write to the database: either the old text with its corrections, or both."""
    desk.api.edit(desk.id, 0, "درست شده")
    for last in range(1, 30):
        desk.api.write_again(desk.id, "online")
        desk.store.set("running", True)
        monkeypatch.setattr("roonevis.system.Lock.take", lambda self: True)
        worker = Worker(desk.home, make=lambda *_: desk.online)
        raw, left = worker.store.db.raw, [last]

        class Dying:
            in_transaction = property(lambda self: raw.in_transaction)

            def execute(self, sql, values=()):
                if left[0] == 0:
                    raise SystemExit("killed")
                done = raw.execute(sql, values)
                left[0] -= not sql.lstrip().startswith(("SELECT", "PRAGMA", "BEGIN"))
                return done

            def close(self):
                raw.close()

        worker.store.db.raw = Dying()
        try:
            worker.run()
            died = False
        except SystemExit:
            died = True
        raw.close()
        store = Store(desk.home)
        store.recover()
        if store.place(desk.id) == "online":
            assert store.others(desk.id) == ["local"]
            kept = store.db.execute("SELECT texts FROM versions").fetchone()["texts"]
            assert json.loads(kept) == {"0": "درست شده"} and store.edits(desk.id) is None
        else:
            assert store.edits(desk.id)[1] == {0: "درست شده"} and not store.others(desk.id)
        assert desk.online.uploads <= 1
        if store.file(desk.id)["state"] == "unknown":
            desk.api.settle(desk.id, "local")  # killed between sending and saving: that is a lost answer
            desk.store.db.execute("DELETE FROM requests")
            desk.online.uploads = 0
        store.close()
        if not died:
            assert store.folder and desk.api.transcript(desk.id)["place"] == "online"
            return
        if desk.store.place(desk.id) == "online":
            return
    raise AssertionError("it never ran to the end")


def test_the_place_she_prefers_sends_nothing(desk, tmp_path):
    desk.api.set_place("online")
    make(tmp_path / "b.wav", 20, seed=1)
    desk.api.add([str(tmp_path / "b.wav")])
    assert desk.api.state()["place"] == "online" and desk.store.files()[1]["engine"] == "local"
    desk.work()
    assert desk.online.uploads == 0


def test_a_database_from_before_the_two_texts(desk):
    desk.store.db.execute("ALTER TABLE results DROP COLUMN place")
    assert Store(desk.home).place(desk.id) == "local"


@pytest.mark.parametrize("hold", [None, {"kind": "no_credit", "engine": "online"}])
@pytest.mark.parametrize("way", ["write again", "settle here", "settle online"])
def test_a_click_about_one_recording_sends_no_other(desk, way, hold):
    """Another one waits to go online, paused or without credit. She was not asked about that one now."""
    api, id = desk.api, desk.id
    if way == "write again":  # a finished one that came from online, and she wants it from this computer too
        id = desk.another("finished", 3)
        desk.work()
    else:
        id = desk.another("lost", 3)
        desk.store.update(id, state="unknown")
    waiting, before = desk.another("b", 1), desk.online.uploads
    desk.store.set("hold", hold)
    if way == "write again":
        assert api.write_again(id, "local")
    else:
        api.settle(id, way.split()[1].replace("here", "local"))
    assert [f["held"] for f in api.state()["files"] if f["id"] == waiting] == [True]
    desk.work()
    assert desk.store.file(id)["state"] == "done" and desk.online.uploads == before + (way == "settle online")
    file = desk.store.file(waiting)
    assert (file["state"], file["engine"]) == ("waiting", "online")
    api.resume()  # the button that says how many are sent
    desk.work()
    assert desk.store.file(waiting)["state"] == "done"


def test_one_more_joins_the_work_that_goes_on(desk):
    waiting = desk.another("b", 1)
    desk.api.start("online")
    desk.api.write_again(desk.id, "online")
    desk.work()
    assert desk.store.file(waiting)["state"] == desk.store.file(desk.id)["state"] == "done" and desk.online.uploads == 2


def test_trying_again_sends_no_more_than_before(desk):
    """Without credit for this one. "Topped up, try again" is about the same work, not about others that wait."""
    waiting = desk.another("b", 1)
    desk.online.trouble = EngineError("no_credit")
    desk.api.write_again(desk.id, "online")
    assert desk.work() == "waiting"
    assert desk.store.get("hold") == {"kind": "no_credit", "engine": "online", "file": desk.id}
    desk.online.trouble = None
    desk.api.resume()
    assert desk.work() == "done" and desk.online.uploads == 1 and desk.store.file(waiting)["state"] == "waiting"


@pytest.mark.parametrize("trouble", [sqlite3.OperationalError("database or disk is full"), SystemExit("killed")])
@pytest.mark.parametrize("after", ["keep mine", "open the app again", "write it after all"])
def test_the_text_file_follows_when_the_second_text_is_not_saved(desk, monkeypatch, trouble, after):
    """The file is written first. If saving fails after that, it must not stay on a text that she doesn't use."""
    api, id = desk.api, desk.id
    api.edit(id, 0, "درست شده")
    api.write_again(id, "online")

    def fail(*_):
        raise trouble

    with monkeypatch.context() as patch:
        patch.setattr(Store, "finish", fail)
        try:
            desk.work()
        except SystemExit:
            pass
    assert desk.text == ["متن", "آنلاین", "است"]
    monkeypatch.setattr("roonevis.system.open_file", lambda path: None)
    assert api.open_text(id), "asking for the file meanwhile is no error"
    desk.store.recover()
    if after == "write it after all":
        desk.store.update(id, state="waiting")
        assert desk.work() == "done" and desk.text == desk.shown() == ["متن", "آنلاین", "است"]
        api.switch_text(id, "local")
    elif after == "keep mine":
        api.remove(id)
    else:
        desk.store.remove(id)
        Api(desk.home)
    assert desk.text[:2] == ["درست", "شده"] == desk.shown()[:2]
    assert api.edit(id, 0, "باز درست شده")["other"] is None, "nobody changed the file outside the app"
    assert desk.text[:3] == ["باز", "درست", "شده"] and len(list((desk.home / "texts").iterdir())) == 1


def test_a_refused_removal_deletes_nothing(desk):
    """The click meets the worker just as it begins."""
    desk.api.write_again(desk.id, "online")
    desk.work()
    desk.api.write_again(desk.id, "local")
    desk.store.save_plan(desk.id, [(0, 15), (15, 30)])
    desk.store.update(desk.id, state="writing")
    assert not desk.store.remove(desk.id) and len(desk.store.pieces(desk.id)) == 2


def test_a_late_change_is_refused_by_the_other_text(desk):
    api, id = desk.api, desk.id
    at = desk.store.result(id)[1][0].start if desk.store.result(id)[1] else 0.0
    api.write_again(id, "online")
    with pytest.raises(ValueError):  # not decided yet: this one is tried again
        api.edit(id, 0, "دیر رسید", "local")
    desk.work()
    assert api.edit(id, 0, "دیر رسید", "local") is None and api.heard(id, at, True, "local") is None
    assert api.restore(id, "local") is None
    assert desk.text == ["متن", "آنلاین", "است"] and desk.store.edits(id) is None and not desk.store.heard(id)
    assert api.edit(id, 0, "به‌موقع", "online")["text"]["edited"]


@pytest.mark.parametrize("place", ["online", "local"])
def test_the_rest_is_only_what_she_saw_counted(desk, place):
    """One is held back while the work is about another. The button counts the one in line, and moves no other."""
    api, held = desk.api, desk.another("held", 1)
    listed = desk.another("listed", 3)
    desk.store.update(listed, engine="local" if place == "online" else "online")
    desk.store.set("only", [desk.id, listed])
    desk.store.set("running", True)
    api.start(place, [listed])
    desk.work()
    assert desk.store.place(listed) == place and desk.online.uploads == (place == "online")
    assert (desk.store.file(held)["state"], desk.store.file(held)["engine"]) == ("waiting", "online")


def test_a_click_just_as_the_work_ends_is_not_forgotten(desk, monkeypatch):
    real, clicked = Store.next_waiting, []

    def then_click(store):
        found = real(store)
        if found is None and not clicked:
            clicked.append(desk.api.write_again(desk.id, "online"))
        return found

    monkeypatch.setattr(Store, "next_waiting", then_click)
    assert desk.work() == "done" and clicked == [True]
    assert desk.store.place(desk.id) == "online" and not desk.store.get("running")
