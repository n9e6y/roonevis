"""The online engine against a badly behaved service on this computer. The question is always: could we pay twice?"""

import json
import socket
import threading

import pytest
from tones import make

from roonevis import audio
from roonevis.engines.scribe import Scribe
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
