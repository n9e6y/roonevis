"""The online engine against a badly behaved service on this computer. The question is always: could we pay twice?"""

import json
import socket
import threading

import pytest
from tones import make

from roonevis import audio
from roonevis.engines import EngineError
from roonevis.engines.scribe import Scribe
from roonevis.model import Word
from roonevis.panel.api import Api
from roonevis.store import Store
from roonevis.worker import Worker

GOOD = json.dumps({"language_code": "fas", "text": "سلام بچه‌ها.", "words": [
    {"text": "سلام", "start": 0.1, "end": 0.5, "type": "word", "logprob": -0.01},
    {"text": " ", "start": 0.5, "end": 0.6, "type": "spacing", "logprob": 0},
    {"text": "بچه‌ها.", "start": 0.6, "end": 1.0, "type": "word", "logprob": -2.5}]})


class Service:
    """Follows a script, one step for each connection: a status and body, "drop early" or "drop late"."""

    def __init__(self, script):
        self.script, self.whole = list(script), 0
        self.requests: list[bytes] = []
        self.socket = socket.create_server(("127.0.0.1", 0))
        self.address = f"http://127.0.0.1:{self.socket.getsockname()[1]}/v1/speech-to-text"
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while self.script:
            step = self.script.pop(0)
            connection, _ = self.socket.accept()
            with connection:
                data = b""
                while b"\r\n\r\n" not in data:
                    data += connection.recv(65536)
                head, body = data.split(b"\r\n\r\n", 1)
                length = next(int(l.split(b":")[1]) for l in head.split(b"\r\n") if l.lower().startswith(b"content-length"))
                if step == "drop early":
                    connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\1\0\0\0\0\0\0\0")
                    continue
                if isinstance(step, tuple) and step[0] == "early":
                    self.answer(connection, *step[1:])
                    connection.shutdown(socket.SHUT_WR)
                    connection.settimeout(0.3)
                    try:
                        while connection.recv(65536):
                            pass
                    except OSError:
                        pass
                    continue
                while len(body) < length:
                    body += connection.recv(65536)
                self.whole += 1
                self.requests.append(head + b"\r\n\r\n" + body)
                if step != "drop late":
                    self.answer(connection, *step)

    @staticmethod
    def answer(connection, status, text):
        data = text.encode()
        connection.sendall(f"HTTP/1.1 {status} X\r\nContent-Length: {len(data)}\r\nConnection: close\r\n\r\n".encode() + data)


@pytest.fixture
def send(tmp_path, monkeypatch):
    monkeypatch.setenv("ROONEVIS_ELEVENLABS_KEY", "secret-key-for-tests")

    def run(script, seconds=20, cap=10.0, sessions=1):
        service = Service(script)
        source = tmp_path / "درس خانم احمدی.wav"
        if not source.exists():
            make(source, seconds)
        for _ in range(sessions):
            worker = Worker(tmp_path, make=lambda *_: Scribe(service.address))
            worker.rest = lambda seconds: None
            store = worker.store
            store.set("text_folder", str(tmp_path / "texts"))
            store.set("cap", cap)
            id, _ = store.add(source, audio.probe(source))
            store.choose_engine("online")
            store.set("running", True)
            worker.run()
        from roonevis.store import Store

        return service, Store(tmp_path), id

    return run


def test_good_answer(send, tmp_path):
    service, store, id = send([(200, GOOD)])
    assert store.file(id)["state"] == "done"
    assert (tmp_path / "texts" / "درس خانم احمدی.txt").read_text(encoding="utf-8") == "سلام بچه‌ها.\n"
    assert "unsure" in [m.reason for m in store.result(id)[1]]
    assert store.spent() == pytest.approx(20 / 3600 * 0.20, rel=0.02)
    # The recording's name can hold a person's name. It must not travel.
    assert "احمدی".encode() not in service.requests[0]
    assert b'name="no_verbatim"\r\n\r\nfalse' in service.requests[0]


def test_lost_answer_is_never_sent_again_by_itself(send):
    service, store, id = send(["drop late", (200, GOOD)], sessions=3)
    assert store.file(id)["state"] == "unknown"
    assert service.whole == 1
    assert store.spent() > 0, "it may have been charged, so count it"


def test_server_error_after_upload_counts_as_maybe_charged(send):
    service, store, id = send([(500, "oops"), (200, GOOD)], sessions=2)
    assert store.file(id)["state"] == "unknown" and service.whole == 1


def test_dropped_during_upload_is_retried_and_paid_once(send):
    service, store, id = send(["drop early", "drop early", (200, GOOD)], seconds=600)
    assert store.file(id)["state"] == "done"
    assert service.whole == 1
    assert store.spent() == pytest.approx(600 / 3600 * 0.20, rel=0.02)


def test_busy_service_is_retried(send):
    service, store, id = send([(429, "slow down"), (429, "slow down"), (200, GOOD)])
    assert store.file(id)["state"] == "done"
    assert store.spent() == pytest.approx(20 / 3600 * 0.20, rel=0.02)


@pytest.mark.parametrize("step, kind", [
    ((401, "invalid key"), "bad_key"),
    (("early", 401, "invalid key"), "bad_key"),
    ((401, '{"detail":{"status":"quota_exceeded"}}'), "no_credit"),
])
def test_refusals_stop_the_work_and_cost_nothing(send, step, kind):
    _, store, id = send([step], seconds=600)
    assert store.get("hold")["kind"] == kind
    assert store.file(id)["state"] == "waiting"
    assert not store.get("running") and store.spent() == 0


def test_cap_stops_before_sending(send):
    service, store, id = send([(200, GOOD)], seconds=600, cap=0.01)
    assert store.get("hold")["kind"] == "cap"
    assert service.whole == 0 and store.spent() == 0


def test_answer_we_paid_for_is_used_after_a_crash(send, monkeypatch):
    from roonevis import output

    real = output.write
    monkeypatch.setattr(output, "write", lambda *a: (_ for _ in ()).throw(OSError("power cut")))
    _, store, _ = send([(200, GOOD)])
    assert store.get("hold")["kind"] == "folder"
    monkeypatch.setattr(output, "write", real)
    service, store, id = send([(200, GOOD)])
    assert store.file(id)["state"] == "done"
    assert service.whole == 0, "the second session must not have uploaded anything"


def test_key_is_in_no_file(send, tmp_path):
    send([(401, "invalid key"), (200, GOOD)], sessions=2)
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert b"secret-key-for-tests" not in path.read_bytes()


def test_never_without_encryption(tmp_path):
    with pytest.raises(ValueError):
        Scribe("http://example.com/x")._connect()


class LosesTheFirstAnswer:
    id = "forgetful"
    dollars_per_hour = 0.20

    def __init__(self):
        self.uploads = 0

    def send(self, audio, on_sent, stop):
        on_sent()
        self.uploads += 1  # the last bytes leave after the mark, like in the real one
        if self.uploads == 1:
            raise EngineError("lost_reply", charged=True)
        return "answer"

    def read(self, reply):
        return [Word(reply, 0.0, 1.0)]


@pytest.fixture
def lost(tmp_path, monkeypatch):
    """One recording whose answer was lost, and one that was never sent. She works in the panel; we are the worker."""
    make(tmp_path / "a.wav", 20), make(tmp_path / "b.wav", 20, seed=1)
    api, engine = Api(tmp_path), LosesTheFirstAnswer()
    monkeypatch.setattr(api._runner, "start", lambda: api._store.set("running", True))
    api._store.set("text_folder", str(tmp_path / "texts"))

    def work():
        api._store.set("running", True)
        Worker(tmp_path, make=lambda *_: engine).run()

    api.add([str(tmp_path / "a.wav")])
    api.start("online")
    work()
    id = api._store.files()[0]["id"]
    assert api._store.file(id)["state"] == "unknown" and engine.uploads == 1
    api.add([str(tmp_path / "b.wav")])
    return api, engine, id, work


def paused_at_once(api, id, path):
    api.settle(id, "local")
    api.pause()


def failed_and_tried_again(api, id, path):
    api.settle(id, "local")
    api._store.update(id, state="failed", error="internal")
    api.retry(id)


def failed_and_added_again(api, id, path):
    api.settle(id, "local")
    api._store.update(id, state="failed", error="internal")
    api.add([str(path)])


def removed_and_added_again(api, id, path):
    api.settle(id, "local")
    api.pause()
    api.remove(id)
    api.add([str(path)])


def agreed_but_changed_her_mind(api, id, path):
    api.settle(id, "online")
    api.pause()
    api.start("local")
    api.pause()


@pytest.mark.parametrize("route", [paused_at_once, failed_and_tried_again, failed_and_added_again,
                                   removed_and_added_again, agreed_but_changed_her_mind])
def test_a_lost_answer_is_never_sent_again_along_with_the_others(lost, tmp_path, route):
    api, engine, id, work = lost
    route(api, id, tmp_path / "a.wav")
    assert api._store.file(id)["state"] == "waiting"
    api.start("online")
    work()
    first, second = api.state()["files"]
    assert first["state"] == "unknown", "it may have been paid for, so she is asked again"
    assert second["state"] == "done" and engine.uploads == 2, "only the other one was sent"
    api.settle(id, "online")  # now she knows, and agrees
    work()
    assert api._store.file(id)["state"] == "done" and engine.uploads == 3


def test_her_yes_to_sending_again_survives_a_pause(lost):
    api, engine, id, work = lost
    api.remove(api._store.files()[1]["id"])
    api.settle(id, "online")
    api.pause()
    api.resume()
    work()
    assert api._store.file(id)["state"] == "done" and engine.uploads == 2


def test_an_answer_that_did_arrive_is_used_without_asking(lost, tmp_path):
    """The second upload was answered, but the text folder is gone. Going here and back online must not ask, or pay."""
    api, engine, id, work = lost
    api.remove(api._store.files()[1]["id"])
    (tmp_path / "file").write_text("not a folder")
    api._store.set("text_folder", str(tmp_path / "file" / "texts"))
    api.settle(id, "online")
    work()
    assert api._store.get("hold")["kind"] == "folder" and engine.uploads == 2
    api._store.set("text_folder", str(tmp_path / "texts"))
    api.start("local")
    api.pause()
    api.start("online")
    work()
    assert api._store.file(id)["state"] == "done" and engine.uploads == 2


def test_dying_while_the_loss_is_noted_does_not_send_it_again(tmp_path, monkeypatch):
    """The process can end after any write to the database. Try them all."""
    monkeypatch.setattr("roonevis.system.Lock.take", lambda self: True)  # the system frees it when a process really dies
    make(tmp_path / "a.wav", 20)
    for last in range(1, 40):
        home = tmp_path / str(last)
        home.mkdir()
        engine = LosesTheFirstAnswer()
        worker = Worker(home, make=lambda *_: engine)
        worker.store.set("text_folder", str(home / "texts"))
        id, _ = worker.store.add(tmp_path / "a.wav", 20)
        worker.store.choose_engine("online")
        worker.store.set("running", True)
        raw, left = worker.store.db.raw, [last]

        class Dying:
            in_transaction = property(lambda self: raw.in_transaction)

            def execute(self, sql, values=()):
                if left[0] == 0:
                    raise SystemExit("killed")
                done = raw.execute(sql, values)
                left[0] -= not sql.startswith(("SELECT", "PRAGMA", "BEGIN")) and not raw.in_transaction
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
        again = Worker(home, make=lambda *_: engine)
        again.store.set("running", True)
        again.run()
        store = Api(home)._store
        lost_one = store.db.execute("SELECT COUNT(*) FROM requests WHERE state='unknown'").fetchone()[0]
        assert engine.uploads == 1 and lost_one == 1 and store.file(id)["state"] == "unknown", f"killed after write {last}"
        if not died:
            return
    raise AssertionError("it never ran to the end")


def test_our_own_mistake_after_the_upload_is_not_sent_again(lost, monkeypatch):
    """The answer came, but it could not be saved. It is paid for, so this isn't an ordinary failure."""
    api, engine, id, work = lost
    second = api._store.files()[1]["id"]
    real = Store.set_request
    monkeypatch.setattr(Store, "set_request", lambda self, request, state, reply=None:
                        real(self, request, state, reply) if state != "done" else (_ for _ in ()).throw(OSError("database")))
    api.settle(id, "local")
    api.pause()
    api.remove(id)
    api._store.choose_engine("online")
    api._store.set("running", True)
    worker = Worker(api._folder, make=lambda *_: engine)
    worker.one(worker.store.next_waiting())
    assert engine.uploads == 2 and api._store.file(second)["state"] == "unknown"


def test_a_request_still_open_also_asks(lost):
    """The worker is busy with another recording, and has not noted yet that this one was lost."""
    api, engine, id, _ = lost
    api._store.db.execute("UPDATE requests SET state='sent'")
    api._store.update(id, state="failed", error="internal")
    api.retry(id)
    api.start("online")
    assert api._store.file(id)["state"] == "unknown"


def test_a_finished_text_is_never_called_unknown(lost, tmp_path):
    api, engine, id, work = lost
    api._store.finish(id, "x", [], [], [], tmp_path / "t.txt", "d")
    api._store.db.execute("UPDATE requests SET state='sent'")
    api._store.recover()
    assert api._store.file(id)["state"] == "done"


def test_her_last_click_wins(lost):
    """She moves the rest to this computer just after the worker looked at the next recording."""
    api, engine, id, _ = lost
    second = api._store.files()[1]["id"]
    api._store.choose_engine("online")
    worker = Worker(api._folder, make=lambda *_: engine)
    seen = worker.store.next_waiting()
    assert seen["id"] == second and seen["engine"] == "online"
    api.start("local")
    worker.one(seen)
    assert engine.uploads == 1 and api._store.file(second)["state"] == "waiting"
