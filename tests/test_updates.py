"""Finding a new version, fetching it, and installing it only when nothing is being written."""

import hashlib
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from roonevis import __version__, updates
from roonevis.panel.api import Api

SETUP = b"the new setup program" * 5000


@pytest.fixture
def github(monkeypatch):
    """A pretend releases page. `answer` is what it says, `asked` what it was asked."""

    class Page(BaseHTTPRequestHandler):
        def do_GET(self):
            server.asked.append((self.path, dict(self.headers)))
            body = server.setup if self.path.endswith(".exe") else json.dumps(server.answer).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Page)
    here = f"http://127.0.0.1:{server.server_port}"
    server.asked, server.setup = [], SETUP
    server.answer = {"tag_name": "v99.0.0", "assets": [
        {"name": "tinyasr-source.zip", "size": 3, "digest": "sha256:0", "browser_download_url": f"{here}/tinyasr-source.zip"},
        {"name": "Roonevis-Setup.exe", "size": len(SETUP), "digest": "sha256:" + hashlib.sha256(SETUP).hexdigest(),
         "browser_download_url": f"{here}/v99.0.0/Roonevis-Setup.exe"}]}
    monkeypatch.setenv("ROONEVIS_UPDATES", f"{here}/latest")
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(updates, "installs", lambda: True)
    api = Api(tmp_path, demo=True)
    api.closed = 0

    def close():
        api.closed += 1

    api._close = close
    yield api
    api._runner.finish()


def settled(api):
    until = time.monotonic() + 10
    while api.state()["update"]["part"] is not None:
        assert time.monotonic() < until
        time.sleep(0.01)
    return api.state()["update"]


@pytest.mark.parametrize("tag, newer", [("v99.0.0", True), ("99.0.0", True), (f"v{__version__}", False), ("v0.0.9", False)])
def test_only_a_newer_version_counts(github, tag, newer):
    github.answer["tag_name"] = tag
    assert bool(updates.newest()) == newer


def test_versions_are_compared_as_numbers(github):
    github.answer["tag_name"] = "v0.10.0"
    assert updates.newest("0.9.9") and not updates.newest("0.10.0") and not updates.newest("0.11.0")


def test_asking_says_nothing_about_her(github):
    updates.newest()
    (path, headers), = github.asked
    assert path == "/latest"
    assert set(headers) == {"Accept-Encoding", "Host", "User-Agent", "Accept", "Connection"}
    assert headers["User-Agent"] == "Roonevis"


@pytest.mark.parametrize("spoil", [
    lambda a: a.update(tag_name="nightly"), lambda a: a.pop("tag_name"), lambda a: a.update(assets=[]),
    lambda a: a["assets"][1].update(digest=None), lambda a: a["assets"][1].update(digest="md5:123")])
def test_an_answer_we_cant_trust_is_not_an_update_and_not_the_newest(github, spoil):
    spoil(github.answer)
    with pytest.raises(OSError):
        updates.newest()


def test_no_internet_is_not_an_answer(monkeypatch):
    monkeypatch.setenv("ROONEVIS_UPDATES", "http://127.0.0.1:9/latest")
    with pytest.raises(OSError):
        updates.newest()


def test_a_changed_setup_is_never_kept(github, tmp_path):
    found = updates.newest()
    github.setup = SETUP[:-1] + b"!"
    with pytest.raises(OSError):
        updates.fetch(found, tmp_path)
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]


def test_old_setups_are_cleared_away(tmp_path):
    for version in (__version__, "0.0.1", "99.0.0"):
        (tmp_path / "updates" / version).mkdir(parents=True)
        (tmp_path / "updates" / version / "Roonevis-Setup.exe").write_bytes(b"x")
    updates.clean(tmp_path)
    assert [p.name for p in (tmp_path / "updates").iterdir()] == ["99.0.0"]


def test_from_looking_to_closing(github, api):
    assert api.state()["update"] is None and not api.state()["newest"]
    assert api._look()
    json.dumps(api.state())
    assert api.state()["update"]["version"] == "99.0.0" and not api.state()["newest"]
    assert api.update()
    settled(api)
    assert api.closed == 1 and api._setup.read_bytes() == SETUP


def test_nothing_newer_is_said_only_after_looking(github, api, monkeypatch):
    github.answer["tag_name"] = f"v{__version__}"
    assert not api.state()["newest"]
    assert api._look()
    assert api.state()["newest"] and api.state()["update"] is None
    monkeypatch.setenv("ROONEVIS_UPDATES", "http://127.0.0.1:9/latest")
    assert not api._look()


def test_work_is_never_interrupted(github, api, monkeypatch):
    api._look()
    api._store.set("running", True)
    monkeypatch.setattr(api._runner, "watch", lambda: None)
    assert api.update() is False and len(github.asked) == 1

    api._store.set("running", False)
    fetch = updates.fetch

    def she_starts_meanwhile(*given):
        setup = fetch(*given)
        api._store.set("running", True)
        return setup

    monkeypatch.setattr(updates, "fetch", she_starts_meanwhile)
    assert api.update()
    assert settled(api)["here"] and not api.closed and api._setup is None
    api._store.set("running", False)
    monkeypatch.setattr(updates, "fetch", fetch)
    assert api.update()
    settled(api)
    assert api.closed == 1 and len(github.asked) == 2, "it was here already"


def test_a_failed_download_says_so_and_can_be_tried_again(github, api):
    api._look()
    github.setup = b"half"
    api.update()
    assert settled(api)["failed"] and not api.closed
    github.setup = SETUP
    api.update()
    assert not settled(api)["failed"] and api.closed == 1


def test_only_our_own_links_open(api, monkeypatch):
    from roonevis import AUTHOR_LINK, PROJECT_LINK, system

    opened = []
    monkeypatch.setattr(system, "open_link", opened.append)
    for what in ("author", "project", "releases"):
        api.open_link(what)
    assert opened == [AUTHOR_LINK, PROJECT_LINK, f"{PROJECT_LINK}/releases/latest"]
    with pytest.raises(ValueError):
        api.open_link("https://example.com")


def test_the_menus_begin_in_the_language_of_the_setup(tmp_path):
    (tmp_path / "language").write_text("en")
    api = Api(tmp_path, demo=True)
    assert api.state()["language"] == "en"
    api.set_language("fa")
    assert Api(tmp_path, demo=True).state()["language"] == "fa", "what she chose in the app wins"
