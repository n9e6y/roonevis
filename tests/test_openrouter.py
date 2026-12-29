"""The same model through OpenRouter, which refuses long recordings: one is sent in parts, each paid for by itself.

The pretend service listens to what was really uploaded. The questions: does every word arrive exactly once, and could
we pay twice?
"""

import http.server
import json
import re
import threading

import pytest
from tones import ToneEngine, make

from roonevis import audio, engines, system
from roonevis.engines import EngineError
from roonevis.engines.openrouter import OpenRouter
from roonevis.engines.scribe import Scribe
from roonevis.panel.api import Api
from roonevis.store import Store
from roonevis.worker import Worker

SHORT_PARTS = '{"online_min": 20, "online_max": 40}'


class Listening:
    """Follows a script for the first requests, then really answers. A step is a status and body, "lose" or "listen"."""

    def __init__(self, folder, script=()):
        self.script, self.folder, self.requests, self.heard = list(script), folder, [], []
        self.credit = {}  # what the service says is left. Nothing: it doesn't answer that.
        service = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                about = service.credit.get(self.path.removeprefix("/api/v1"))
                data = json.dumps({"data": about}).encode()
                self.send_response(200 if about else 403)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                service.requests.append((dict(self.headers), body))
                step = service.script.pop(0) if service.script else "listen"
                if step == "lose":
                    self.close_connection = True
                    return
                status, text = (200, service.listen(body)) if step == "listen" else step
                data = text.encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.address = f"http://127.0.0.1:{server.server_port}/api/v1/audio/transcriptions"

    def listen(self, body):
        sound = body.split(b"Content-Type: audio/ogg\r\n\r\n")[1].rsplit(b"\r\n--", 1)[0]
        path = self.folder / f"upload{len(self.requests)}.ogg"
        path.write_bytes(sound)
        audio.decode(path, path.with_suffix(".pcm"))
        seconds = audio.length(path.with_suffix(".pcm"))
        self.heard.append(seconds)
        words = ToneEngine().hear(audio.read(path.with_suffix(".pcm"), 0, seconds), 0)
        return json.dumps({"text": " ".join(w.text for w in words), "duration": seconds, "words": [
            {"word": w.text, "start": w.start, "end": w.end, "confidence": 0.9} for w in words]})


class Desk:
    """One recording that goes online. Each `work` is a new session of the app."""

    def __init__(self, folder, monkeypatch):
        monkeypatch.setenv("ROONEVIS_OPENROUTER_KEY", "sk-or-v1-secret-for-tests")
        monkeypatch.delenv("ROONEVIS_ELEVENLABS_KEY", raising=False)
        self.home, self.uploads = folder / "home", folder / "uploads"
        self.home.mkdir(), self.uploads.mkdir()
        (self.home / "tuning.json").write_text(SHORT_PARTS)
        self.source = folder / "درس خانم احمدی.wav"
        self.said = make(self.source, 150)
        self.api = Api(self.home)
        monkeypatch.setattr(self.api._runner, "watch", lambda: None)
        self.store = self.api._store
        self.store.set("text_folder", str(folder / "texts"))
        self.api.add([str(self.source)])
        self.id = self.store.files()[0]["id"]
        self.text = folder / "texts" / "درس خانم احمدی.txt"

    def service(self, *script):
        return Listening(self.uploads, script)

    def work(self, service, engine=OpenRouter):
        self.store.set("running", True)
        worker = Worker(self.home, make=lambda *_: engine(service.address))
        worker.rest = lambda seconds: None
        worker.run()
        return self.store.file(self.id)["state"]

    def words(self):
        return self.text.read_text(encoding="utf-8").split()


@pytest.fixture
def desk(tmp_path, monkeypatch):
    return Desk(tmp_path, monkeypatch)


def test_every_word_arrives_once_though_it_is_sent_in_parts(desk):
    service = desk.service()
    desk.api.start("online")
    assert desk.work(service) == "done"
    assert desk.words() == desk.said
    assert len(service.requests) >= 4 and max(service.heard) <= 40 + 2 * 2 + 0.1
    words = desk.store.result(desk.id)[0]
    assert words == sorted(words, key=lambda w: w.start) and words[-1].end > 140, "times count from the start of the recording"
    assert desk.store.spent() == pytest.approx(sum(service.heard) / 3600 * 0.20, rel=0.02)


def test_what_is_sent(desk):
    service = desk.service()
    desk.api.start("online")
    desk.work(service)
    for headers, body in service.requests:
        assert headers["Authorization"] == "Bearer sk-or-v1-secret-for-tests"
        fields = dict(re.findall(rb'name="([^"]+)"\r\n\r\n(.*?)\r\n--', body, re.S))
        assert fields[b"model"] == b"elevenlabs/scribe-v3" and fields[b"language"] == b"fa"
        assert fields[b"response_format"] == b"verbose_json" and fields[b"timestamp_granularities[]"] == b"word"
        rules = json.loads(fields[b"provider"])
        assert rules["zdr"] is True and rules["data_collection"] == "deny" and rules["only"] == ["elevenlabs"]
        assert rules["options"]["elevenlabs"] == {"tag_audio_events": False, "no_verbatim": False}
        assert "احمدی".encode() not in body, "the recording's name can hold a person's name"
    for path in desk.home.rglob("*"):
        assert not path.is_file() or b"secret-for-tests" not in path.read_bytes()


def test_a_lost_answer_costs_one_part_and_is_sent_again_only_after_her_yes(desk):
    service = desk.service("listen", "lose")
    desk.api.start("online")
    assert desk.work(service) == "unknown" and len(service.requests) == 2
    assert desk.work(service) == "unknown" and len(service.requests) == 2, "a new session sends nothing by itself"
    before = desk.store.spent()
    desk.api.settle(desk.id, "online")
    assert desk.work(service) == "done"
    assert desk.words() == desk.said
    first, lost, again = (body for _, body in service.requests[:3])
    assert len(first) != len(lost) and len(lost) == len(again), "the first part was not sent again"
    assert desk.store.spent() > before, "the lost one stays counted"


@pytest.mark.parametrize("route", ["here and back", "removed and added"])
def test_a_lost_part_is_never_sent_again_along_with_the_others(desk, route):
    """The parts before it were answered. That must not make the recording look settled."""
    service = desk.service("listen", "lose")
    desk.api.start("online")
    desk.work(service)
    desk.api.settle(desk.id, "local")
    desk.api.pause()
    if route == "removed and added":
        desk.api.remove(desk.id)
        desk.api.add([str(desk.source)])
    desk.api.start("online")
    assert desk.work(service) == "unknown" and len(service.requests) == 2


def test_out_of_credit_halfway_goes_on_from_there(desk):
    used_up = (403, json.dumps({"error": {"code": 403, "message": "Key limit exceeded ($5 of $5 used; resets 2027-01-01T00:00:00Z)."}}))
    service = desk.service("listen", "listen", used_up)
    desk.api.start("online")
    assert desk.work(service) == "waiting" and desk.store.get("hold")["kind"] == "no_credit"
    assert 0 < desk.store.file(desk.id)["progress"] < 1
    paid = desk.store.spent()
    assert paid == pytest.approx(sum(service.heard) / 3600 * 0.20, rel=0.02)
    assert desk.work(service) == "done" and desk.words() == desk.said
    assert desk.store.spent() == pytest.approx(sum(service.heard) / 3600 * 0.20, rel=0.02)


def test_she_can_finish_on_this_computer_after_a_few_parts(desk):
    service = desk.service("listen", (402, '{"error":{"code":402,"message":"Insufficient credits"}}'))
    desk.api.start("online")
    desk.work(service)
    desk.api.start("local")
    file = desk.store.file(desk.id)
    assert file["engine"] == "local" and file["progress"] == 0
    desk.store.set("running", True)
    Worker(desk.home, make=lambda *_: ToneEngine()).run()
    assert desk.store.file(desk.id)["state"] == "done" and desk.words() == desk.said
    assert len(service.requests) == 2


def test_too_little_credit_for_the_whole_recording_is_seen_before_the_first_part(desk):
    price = 150 / 3600 * 0.20
    service = desk.service()
    service.credit = {"/key": {"limit_remaining": price * 0.9, "usage": 0}}
    desk.api.start("online")
    desk.work(service)
    assert desk.store.get("hold")["kind"] == "no_credit" and not service.requests and not desk.store.spent()
    service.credit = {"/key": {"limit_remaining": price * 1.1, "usage": 0}}
    assert desk.work(service) == "done" and desk.words() == desk.said


@pytest.mark.parametrize("key, account, left", [
    ({"limit_remaining": 1, "usage": 0.5}, {"total_credits": 13, "total_usage": 8.85}, 1),
    ({"limit_remaining": 1, "usage": 0.5}, {"total_credits": 5, "total_usage": 4.8}, 0.2),
    ({"limit_remaining": None, "usage": 0.5}, {"total_credits": 5, "total_usage": 2}, 3),
    ({"limit_remaining": 2, "usage": 0.5}, None, 2),
    ({"limit_remaining": None, "usage": 0.5}, None, None),
    ({"limit_remaining": -0.1, "usage": 1.1}, None, 0),
])
def test_what_is_left_is_whichever_ends_first(desk, monkeypatch, key, account, left):
    service = desk.service()
    service.credit = {"/key": key, "/credits": account}
    monkeypatch.setenv("ROONEVIS_OPENROUTER_ADDRESS", service.address)
    assert desk.api.credit() == {"left": left and pytest.approx(left), "used": key["usage"], "problem": None}


@pytest.mark.parametrize("answer", [None, [], "x", {"limit_remaining": "much"}, {"limit_remaining": {}}])
def test_an_odd_answer_about_the_credit_stops_nothing(desk, monkeypatch, answer):
    service = desk.service()
    service.credit = {"/key": answer}
    monkeypatch.setattr(OpenRouter, "_ask", lambda self, what: answer)
    monkeypatch.setenv("ROONEVIS_OPENROUTER_ADDRESS", service.address)
    assert desk.api.credit() == {"left": None, "used": None, "problem": "busy"}
    desk.api.start("online")
    assert desk.work(service) == "done" and desk.words() == desk.said


def test_an_amount_in_quotes_is_an_amount(monkeypatch):
    monkeypatch.setattr(OpenRouter, "_ask", lambda self, what: {"limit_remaining": "5.00", "usage": "1"} if what == "/key" else {})
    assert OpenRouter().credit() == {"left": 5.0, "used": 1.0}


def test_no_credit_to_show(desk, monkeypatch):
    monkeypatch.setenv("ROONEVIS_OPENROUTER_ADDRESS", "http://127.0.0.1:9/api/v1/audio/transcriptions")
    assert desk.api.credit()["problem"] == "offline"
    monkeypatch.setenv("ROONEVIS_ELEVENLABS_KEY", "x")
    assert desk.api.credit()["problem"] == "not_told"


def test_another_key_in_the_middle_of_a_recording(desk, monkeypatch):
    """She changes the key while it is being sent. The next part goes with the new one."""
    service = desk.service()
    real = OpenRouter.send

    def then_change(self, *a):
        monkeypatch.setenv("ROONEVIS_ELEVENLABS_KEY", "another")
        return real(self, *a)

    monkeypatch.setattr(OpenRouter, "send", then_change)
    desk.store.set("running", True)
    desk.api.start("online")
    Worker(desk.home, make=lambda *_: (Scribe if engines.service() == "elevenlabs" else OpenRouter)(service.address)).run()
    assert desk.store.file(desk.id)["state"] == "done" and desk.words() == desk.said and len(service.requests) == 2


def test_parts_without_word_times_lose_nothing(desk):
    """Their times are a guess, so no word may be dropped because of them, and she is told where."""
    service, real = desk.service(), Listening.listen
    service.listen = lambda body: json.dumps({"text": json.loads(real(service, body))["text"]}) \
        if len(service.requests) in (2, 3) else real(service, body)
    desk.api.start("online")
    assert desk.work(service) == "done"
    left = iter(desk.words())
    assert all(word in left for word in desk.said), "every word, in order. Some around the cuts are there twice."
    words, marks = desk.store.result(desk.id)
    assert [w.start for w in words] == sorted(w.start for w in words)
    assert len([m for m in marks if m.reason == "seam"]) >= 3


def test_an_answer_we_cannot_use_is_kept_and_not_logged(desk, caplog):
    service = desk.service((200, "سلام بچه‌ها، این متن نیمه‌کار"))
    desk.api.start("online")
    assert desk.work(service) == "unknown"
    assert "سلام" not in caplog.text
    assert "سلام" in desk.store.db.execute("SELECT reply FROM requests").fetchone()["reply"]


def test_only_the_lost_part_is_in_doubt(desk):
    service = desk.service("listen", "lose")
    desk.api.start("online")
    desk.work(service)
    [file] = desk.api.state()["files"]
    assert 0 < file["lost"] <= 44.1 / 3600 * 0.20
    desk.api.settle(desk.id, "local")
    assert desk.store.file(desk.id)["progress"] == 0, "nothing of it was written here"


def test_another_key_pays_only_for_the_rest(desk, monkeypatch):
    """Two parts came through OpenRouter. ElevenLabs itself takes long recordings, so it gets the rest in one go."""
    service = desk.service("listen", "listen", (401, '{"error":{"code":401,"message":"User not found."}}'))
    desk.api.start("online")
    desk.work(service)
    assert desk.store.get("hold")["kind"] == "bad_key"
    monkeypatch.setenv("ROONEVIS_ELEVENLABS_KEY", "another")
    assert desk.work(service, Scribe) == "done"
    assert desk.words() == desk.said and len(service.requests) == 4
    assert sum(service.heard) < 150 + 3 * 2 * 2 + 1


@pytest.mark.parametrize("status, body, kind, charged", [
    (400, "Invalid", "rejected", False),
    (401, "User not found.", "bad_key", False),
    (402, "Insufficient credits", "no_credit", False),
    (402, '{"error":{"metadata":{"limit_source":"openrouter_in_flight_budget"}}}', "busy", False),
    (403, "Key limit exceeded ($1 of $1 used; resets 2027-01-01).", "no_credit", False),
    (403, "This model is not available in your region.", "bad_key", False),
    (404, "No endpoints found matching your data policy", "busy", False),
    (413, "Request payload too large", "rejected", False),
    (429, "Rate limit exceeded: too many credits", "busy", False),
    (408, "timed out", "lost_reply", True),
    (502, "credit", "lost_reply", True),
    (524, "timeout", "lost_reply", True),
    (200, '{"error":{"code":429,"message":"slow down"}}', "lost_reply", True),
    (200, '{"error":{"code":502,"message":"Provider returned error"}}', "lost_reply", True),
    (200, "not json", "lost_reply", True),
])
def test_refusals(tmp_path, monkeypatch, status, body, kind, charged):
    monkeypatch.setenv("ROONEVIS_OPENROUTER_KEY", "sk-or-x")
    (tmp_path / "a.ogg").write_bytes(b"sound")
    engine = OpenRouter(Listening(tmp_path, [(status, body)]).address)
    with pytest.raises(EngineError) as error:
        engine.send(tmp_path / "a.ogg", lambda: None, lambda: False)
    assert (error.value.kind, error.value.charged) == (kind, charged)


def test_a_text_without_word_times_is_not_lost():
    """We asked for them, but a paid answer must never turn into an empty text."""
    read = OpenRouter().read
    words = read(json.dumps({"text": "یک دو سه چهار", "duration": 8.0, "words": [],
                             "segments": [{"text": "یک دو", "start": 0, "end": 2}, {"text": "سه چهار", "start": 5, "end": 8}]}))
    assert [w.text for w in words] == ["یک", "دو", "سه", "چهار"] and not any(w.timed for w in words)
    some = read(json.dumps({"text": "یک دو، سه", "words": [{"word": "یک", "start": 0, "end": 1}]}))
    assert [w.text for w in some] == ["یک", "دو،", "سه"], "words that are only in the text count too"
    unclear = read(json.dumps({"text": "یک دو", "words": [{"word": "یک", "start": 0, "end": 1}, {"word": "دو", "start": None, "end": None}]}))
    assert [w.text for w in unclear] == ["یک", "دو"]
    assert read('{"text": "", "words": []}') == []


def test_words_without_punctuation_keep_their_times_and_get_it_from_the_text():
    timed = [{"word": w, "start": i, "end": i + 1} for i, w in enumerate(["سلام", "بچه‌ها", "خوبید"])]
    words = OpenRouter().read(json.dumps({"text": "سلام، بچه‌ها! خوبید؟", "words": timed}))
    assert [(w.text, w.start, w.timed) for w in words] == [("سلام،", 0, True), ("بچه‌ها!", 1, True), ("خوبید؟", 2, True)]
    other = OpenRouter().read(json.dumps({"text": "سلام، بچه ها! خوبید؟", "words": timed}))
    assert [(w.text, w.timed) for w in other] == [("سلام", True), ("بچه‌ها", True), ("خوبید", True)], "split in another way"


def test_a_sign_that_was_spoken_is_never_lost():
    read = lambda text, *words: [w.text for w in OpenRouter().read(json.dumps(
        {"text": text, "words": [{"word": w, "start": i, "end": i + 1} for i, w in enumerate(words)]}))]
    assert read("حدود ۵۰ ٪ بود.", "حدود", "۵۰", "بود") == ["حدود", "۵۰", "٪", "بود."]
    assert read("دو + سه", "دو", "سه") == ["دو", "+", "سه"] and read("دو + سه", "دو", "+", "سه") == ["دو", "+", "سه"]
    assert read("می رود ۵۰ ٪", "می‌رود", "۵۰") == ["می", "رود", "۵۰", "٪"], "split in another way: then the text itself"


def test_the_app_knows_whose_key_it_is(tmp_path, monkeypatch):
    keys = {}
    monkeypatch.setattr(system, "save_key", keys.__setitem__)
    monkeypatch.setattr(system, "read_key", keys.get)
    monkeypatch.setattr(system, "forget_key", lambda name: keys.pop(name, None))
    api = Api(tmp_path)
    assert not api.state()["online"]["ready"]
    assert api.save_key(" sk-or-v1-abc ") and keys == {"openrouter": "sk-or-v1-abc"}
    assert api.state()["online"]["ready"] and api.state()["online"]["service"] == "openrouter"
    assert isinstance(engines.make("online", tmp_path, None), OpenRouter)
    assert api.save_key("sk_abc") and keys == {"elevenlabs": "sk_abc"}, "one key at a time, or she could not tell which is used"
    assert api.state()["online"]["service"] == "elevenlabs"
    assert type(engines.make("online", tmp_path, None)) is Scribe
    api.forget_key()
    assert not keys and not api.state()["online"]["ready"]


def test_a_database_from_before_the_parts(tmp_path):
    """Her paid answers from an older version are found again, and are the whole recording."""
    store = Store(tmp_path)
    store.db.execute("DROP TABLE requests")
    store.db.execute("CREATE TABLE requests (id INTEGER PRIMARY KEY, file INTEGER, name TEXT NOT NULL, service TEXT NOT NULL, "
                     "dollars REAL NOT NULL, state TEXT NOT NULL, month TEXT NOT NULL, reply TEXT)")
    store.db.execute("INSERT INTO requests VALUES (1, 7, 'a', 's', 0.2, 'done', '2026-12', 'answer')")
    store.close()
    answers = Store(tmp_path).answers(7)
    assert [(a["reply"], a["start"]) for a in answers] == [("answer", None)]
