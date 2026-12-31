"""What the panel can ask for. Every public method here can be called from JavaScript.

The panel asks for `state()` once a second and draws it. All other methods are her actions.
No method here changes a recording, and none sends a recording anywhere except `start`, `settle`,
`resume` and `write_again`, for what she chose online. `credit` asks the service what is left on the key.
By itself the app only asks GitHub whether there is a new version (`updates.py`).
"""

import json
import logging
import os
import threading
import time
import uuid
from pathlib import Path

import numpy as np

from .. import AUTHOR, AUTHOR_LINK, PROJECT_LINK, __version__, audio, editing, engines, export, output, search, subtitles, system, tuning, updates
from ..audio import AudioError
from ..engines import EngineError, models
from ..model import Mark, Word, from_rows
from ..runner import Runner
from ..store import Store

log = logging.getLogger("roonevis")

SOUNDS = {".mp3", ".m4a", ".wav", ".ogg", ".opus", ".flac", ".aac", ".wma", ".amr", ".3gp", ".mp4", ".mkv", ".mov",
          ".webm", ".avi", ".m4b", ".aif", ".aiff"}
ONLINE_SPEED = 30.0  # times real time, until we have measured one
LINKS = {"author": AUTHOR_LINK, "project": PROJECT_LINK, "releases": f"{PROJECT_LINK}/releases/latest"}
FIRST = 5  # places shown of each recording, until she asks for all of them
LOOK_AGAIN, LOOK_AGAIN_OFFLINE = 24 * 3600, 10 * 60  # seconds


def pick_out(words: list[Word], marks: list[Mark]) -> list[dict]:
    """Split a paragraph into plain stretches and marked ones, in order. `times`: when each word of a stretch is said."""
    runs: list[dict] = []
    left = list(marks)
    for word in words:
        while left and left[0].end <= word.start:
            mark = left.pop(0)
            if not (runs and runs[-1].get("at") == mark.start):
                runs.append({"text": "", "at": mark.start, "reason": mark.reason, "times": []})  # nothing written here
        inside = left[0] if left and left[0].start < word.end and word.start < left[0].end else None
        at = inside.start if inside else None
        said = len(word.text.split())
        times = [round(word.start + i * (word.end - word.start) / said, 2) for i in range(said)]
        if runs and runs[-1].get("at") == at and runs[-1]["text"]:
            runs[-1]["text"] += " " + word.text
            runs[-1]["times"] += times
        else:
            runs.append({"text": word.text, "at": at, "reason": inside.reason if inside else None, "times": times})
    return runs


class DownloadStopped(Exception):
    """She pressed stop."""


class Api:
    def __init__(self, folder: Path, demo: bool = False):
        self._store = Store(folder)
        self._runner = Runner(self._store, demo)
        self._folder, self._demo = folder, demo
        self._window = None  # set by the app
        self._use_model()
        self._writing = threading.RLock()  # one change to her files at a time: every click has its own thread
        self._drawing = threading.Lock()  # one recording at a time is measured for its drawing
        self._typing = False
        self._folded: dict[int, tuple[tuple, str]] = {}  # her texts as they are searched
        self._follow()
        self._download: float | None = None
        self._download_failed = False
        self._download_unwanted = False
        self._measuring = False
        self._service: str | None = None  # whose key we have, "" for none, None before we looked
        self._first_language = self._language_of_setup()
        self._update: updates.Update | None = None
        self._newest = False  # we looked, and there was nothing newer
        self._arriving: float | None = None  # how much of the new version is here
        self._update_failed = False
        self._setup: Path | None = None  # run this when the window is closed
        self._close = lambda: None  # set by the app

    def _use_model(self) -> None:
        self._tuning = models.chosen(self._store, tuning.load(self._folder))
        self._package = models.package(self._tuning.local_model)
        if self._store.get("speed_of") != self._tuning.local_model:  # the speed we know is another model's
            self._store.set("speed", None)
            self._store.set("speed_of", self._tuning.local_model)

    # State

    def state(self) -> dict:
        self._runner.watch()
        store = self._store
        written, only = store.written(), store.get("only") if store.get("running", False) else None
        files = [self._describe(f, f["id"] in written, only) for f in store.files()]
        ready = self._demo or models.installed(self._folder, self._tuning)
        speed = store.get("speed")
        if ready and speed is None and not self._measuring and not store.get("running", False):
            self.measure()
        return {
            "version": __version__, "demo": self._demo, "language": store.get("language", self._first_language), "files": files,
            "running": store.get("running", False), "stopping": self._runner.alive() and not store.get("running"),
            "hold": store.get("hold"), "recent": self._recent(files), "battery": system.on_battery(),
            "local": {"ready": ready, "speed": speed, "measuring": self._measuring, "download": self._download,
                      "download_failed": self._download_failed, "model": self._tuning.local_model,
                      "title": models.TITLES.get(self._tuning.local_model, self._tuning.local_model),
                      "models": [{"name": name, "title": models.TITLES[name], "megabytes": round(models.package(name).size / 1e6),
                                  "here": self._demo or models.package(name).installed(self._folder / "models" / name)}
                                 for name in models.offered()]},
            "online": {"ready": self._demo or bool(self._whose_key()), "service": self._whose_key() or "elevenlabs", "speed": store.get("online_speed", ONLINE_SPEED),
                       "price": 0.20, "spent": store.spent()},
            "place": store.get("place", "local"), "follow": store.get("follow", True),
            "folder": str(self._text_folder()), "home": str(self._folder),
            "author": AUTHOR, "newest": self._newest, "update": self._update and {
                "version": self._update.version, "megabytes": round(self._update.setup.size / 1e6), "part": self._arriving,
                "failed": self._update_failed, "here": self._update.here(self._folder), "installs": updates.installs()},
        }

    def _describe(self, file, written: bool, only: list[int] | None) -> dict:
        return {"id": file["id"], "name": file["name"], "seconds": file["duration"], "engine": file["engine"],
                "state": file["state"], "progress": file["progress"], "error": file["error"],
                "marks": file["marks"], "again": written and file["state"] != "done",
                "held": only is not None and file["id"] not in only and file["state"] == "waiting",
                "lost": self._store.doubtful_cost(file["id"]) if file["state"] == "unknown" else 0.0}

    def _recent(self, files: list[dict]) -> str:
        """The last words written, so she can see that it really works. Also while it is paused."""
        busy = next((f for f in files if f["state"] in ("writing", "preparing", "waiting") and f["engine"] == "local"
                     and f["progress"] > 0), None)
        if not busy:
            return ""
        last = self._store.last_heard(busy["id"])
        if not last:
            return ""
        words = [w.text for w in from_rows(json.loads(last["words"])) if last["start"] <= w.start < last["end"]]
        return " ".join(words[-24:])

    def _text_folder(self) -> Path:
        return Path(self._store.get("text_folder") or system.texts_folder())

    def _whose_key(self) -> str:
        if self._service is None:
            self._service = engines.service() or ""
        return self._service

    # Recordings

    def choose_files(self) -> dict | None:
        import webview

        kinds = " ".join(f"*{e}" for e in sorted(SOUNDS)).replace(" ", ";")
        chosen = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True,
                                                 file_types=(f"Audio ({kinds})", "All files (*.*)"))
        return self.add([str(p) for p in chosen]) if chosen else None

    def add(self, paths: list[str]) -> dict:
        found: list[Path] = []
        for path in map(Path, paths):
            if path.is_dir():
                found += sorted(p for p in path.rglob("*") if p.suffix.lower() in SOUNDS)
            else:
                found.append(path)
        added, known, skipped = 0, 0, []
        for path in found:
            try:
                _, new = self._store.add(path, audio.probe(path))
                added, known = added + new, known + (not new)
            except AudioError as error:
                skipped.append({"name": path.name, "why": error.kind})
            except OSError:
                skipped.append({"name": path.name, "why": "broken"})
        self._follow()
        return {"added": added, "known": known, "skipped": skipped}

    def remove(self, id: int) -> None:
        hold = self._store.get("hold")
        if self._store.remove(id) and hold and hold.get("file") == id and not self._store.get("running", False):
            self._store.set("hold", None)  # that was about this one. The others wait for her, as after a pause.
        self._follow()

    def retry(self, id: int) -> None:
        """Put a failed recording back in line. On this computer: trying again is never a choice for online."""
        if self._store.file(id)["state"] == "failed":
            self._store.bring_here(id)
            self._follow()

    def clear_finished(self) -> None:
        self._store.hide_finished()

    # Work

    def start(self, engine: str, only: list[int] | None = None) -> None:
        """Move what is waiting to this engine and work. Choosing "online" here is her consent.

        `only`: the ones she saw counted, while others are held back.
        """
        if engine not in ("local", "online"):
            raise ValueError(engine)
        self._store.choose_engine(engine, only)
        self._follow()
        self._runner.start(only)

    def resume(self) -> None:
        """Go on with everything: the button says how many are sent. After a problem, only with what was going on."""
        self._runner.start(self._store.get("only") if self._store.get("hold") else None)

    def pause(self) -> None:
        self._runner.pause()

    def settle(self, id: int, engine: str) -> None:
        """Her answer about a recording that may already have been paid for. It says nothing about others that wait."""
        if self._store.file(id)["state"] == "unknown":
            if engine == "local":
                self._store.bring_here(id)
                self._follow()
            else:
                self._store.update(id, state="waiting", engine=engine)
            if self._store.file(id)["state"] == "waiting":
                self._runner.start([id])

    def write_again(self, id: int, engine: str) -> bool:
        """The other text of a finished recording. Choosing "online" here is her consent, for this recording alone."""
        if engine not in ("local", "online"):
            raise ValueError(engine)
        with self._writing:
            begun = self._store.write_again(id, engine)
        if begun:
            self._runner.start([id])
        return begun

    def switch_text(self, id: int, place: str) -> dict:
        """Use the text from the other place. Her text file follows."""
        with self._writing:
            if not self._store.swap(id, place):
                raise ValueError("no such text")
            other = self._catch_up(id)
            return {"text": self._transcript(id), "other": other}

    # Reading

    def _edited(self, id: int) -> tuple[list[editing.Part], list[Mark], list[int], dict[int, str]] | None:
        """The text with her corrections in it, the doubtful places that are left, and the corrections themselves.

        None while it is being written a second time: a correction made meanwhile could land in the wrong text.
        """
        result = self._store.result(id)
        if not result or self._store.file(id)["state"] != "done":
            return None
        words, marks = result
        breaks, texts = self._store.edits(id) or (output.breaks(words, self._tuning), {})
        return *editing.apply(words, marks, breaks, texts, self._store.heard(id)), breaks, texts

    def transcript(self, id: int) -> dict | None:
        if self._store.file(id)["state"] == "done":
            self._catch_up(id)
        return self._transcript(id)

    def _transcript(self, id: int) -> dict | None:
        found = self._edited(id)
        if not found:
            return None
        parts, marks, _, texts = found
        shown, used = [], 0
        for index, (of, start, part) in enumerate(parts):
            until = parts[index + 1].start if index + 1 < len(parts) else float("inf")
            mine = []
            while used < len(marks) and marks[used].start < until:
                mine.append(marks[used])
                used += 1
            runs = pick_out(part, mine)
            there = {r["at"] for r in runs}
            tail = [m for m in mine if m.start not in there]  # after the last word, or inside a bigger place
            runs += [{"text": "", "at": m.start, "reason": m.reason, "times": []} for m in tail]
            shown.append({"of": of, "start": start, "runs": runs})
        if not parts:
            shown = [{"of": None, "start": m.start, "runs": [{"text": "", "at": m.start, "reason": m.reason, "times": []}]} for m in marks]
        file = self._store.file(id)
        source = Path(file["path"])
        return {"id": id, "name": file["name"], "seconds": file["duration"], "paragraphs": shown,
                "sound": source.as_uri() if source.exists() else None, "edited": bool(texts or self._store.heard(id)),
                "behind": bool(file["behind"]),
                "text_exists": Path(file["text_path"]).exists(), "loud": self._store.shape(id),
                "place": self._store.place(id), "others": self._store.others(id)}

    def search(self, query: str, id: int | None = None) -> dict:
        """Where her texts say this, also those she cleared from the list. Only on this computer.

        `found` is None if there is too little to look for. Of each recording the first places, and how many there are.
        With `id`: every place in that recording. Not searched: `busy`, whose second text isn't finished, so that they can't
        be opened now, and the other text of `aside`.
        """
        looked = search.pattern(query)
        busy = len(self._store.written()) - len(texts := self._store.finished())
        if looked is None:
            return {"found": None, "busy": busy, "aside": 0}
        found = []
        for text in texts:
            if id not in (None, text["id"]):
                continue
            words, stamp = None, (text["text_digest"], text["place"], text["texts"])
            known, folded = self._folded.get(text["id"], (None, ""))
            if known != stamp:
                words = self._said(text["id"])
                folded = search.fold([w for w, _ in words])
                if [tuple(t) for t in self._store.finished(text["id"])] == [tuple(text)]:  # she changed nothing meanwhile
                    self._folded[text["id"]] = stamp, folded
            hits = search.find(looked, folded)
            named = bool(looked.search(search.fold(text["name"].split())))
            if not hits and not named:
                continue
            words = words or (self._said(text["id"]) if hits else [])
            shown = []
            for hit in hits if id is not None else hits[:FIRST]:
                if hit.last < len(words):  # else she changed the text this very moment
                    before, itself, after = search.around([w for w, _ in words[: hit.last + 1 + search.AFTER]], hit)
                    shown.append({"at": words[hit.first][1], "until": words[hit.last][1], "before": before, "words": itself, "after": after})
            found.append({"id": text["id"], "name": text["name"], "seconds": text["duration"], "named": named,
                          "count": len(hits), "hits": shown})
        return {"found": found, "busy": busy, "aside": self._store.set_aside()}

    def _said(self, id: int) -> list[tuple[str, float]]:
        """The words of her text one by one, with the same times as on the page."""
        edited = self._edited(id) if self._store.edits(id) else None
        words = [w for p in edited[0] for w in p.words] if edited else (self._store.result(id) or ([],))[0]
        said = []
        for word in words:
            texts = word.text.split()
            said += [(t, round(word.start + i * (word.end - word.start) / len(texts), 2)) for i, t in enumerate(texts)]
        return said

    def _late(self, id: int, place: str | None) -> bool:
        """She did this in the text from `place`, and it is no longer the one in use. It must not land in the other."""
        return place is not None and self._store.file(id)["state"] == "done" and self._store.place(id) != place

    def edit(self, id: int, of: int, text: str, place: str | None = None) -> dict | None:
        """What she typed in one paragraph. Saved here first, then in her text file. None: too late for that text."""
        with self._writing:
            if self._late(id, place):
                return None
            found = self._edited(id)
            if not found or not 0 <= of < len(found[2]):
                raise ValueError("nothing to edit")
            _, _, breaks, texts = found
            words, _ = self._store.result(id)
            if editing.same(text, words[breaks[of] : [*breaks, len(words)][of + 1]]):
                texts.pop(of, None)
            else:
                texts[of] = text
            return self._keep(id, breaks, texts, self._store.heard(id))

    def heard(self, id: int, at: float, done: bool = True, place: str | None = None) -> dict | None:
        """She listened to the doubtful place that starts at `at`: it is right, or only noise. False takes that back."""
        with self._writing:
            if self._late(id, place):
                return None
            found = self._edited(id)
            if not found or at not in [m.start for m in self._store.result(id)[1]]:
                raise ValueError("no doubtful place there")
            heard = self._store.heard(id)
            return self._keep(id, found[2], found[3], heard | {at} if done else heard - {at})

    def restore(self, id: int, place: str | None = None) -> dict | None:
        """Back to what the engine wrote."""
        with self._writing:
            if self._late(id, place):
                return None
            return self._keep(id, self._edited(id)[2], {}, frozenset())

    def _keep(self, id: int, breaks: list[int], texts: dict[int, str], heard: frozenset[float]) -> dict:
        words, marks = self._store.result(id)
        _, left = editing.apply(words, marks, breaks, texts, heard)
        self._store.save_edits(id, breaks, texts, heard, len(left))
        other = self._catch_up(id)
        return {"text": self._transcript(id), "other": other}

    def _catch_up(self, id: int) -> str | None:
        """Bring her text file up to date. The new name, if she changed the old one in another program: that one stays."""
        with self._writing:
            file = self._store.file(id)
            if not file["behind"] or file["state"] != "done":  # while the second text is written, the file is the worker's
                return None
            before = Path(file["text_path"])
            try:
                path, digest = output.write(output.as_text([p.words for p in self._edited(id)[0]]).encode(), before.parent,
                                            file["name"], (file["text_path"], file["text_digest"]))
            except OSError as error:
                log.warning("recording %d: the text file can't be written: %s", id, type(error).__name__)
                return None
            self._store.update(id, text_path=str(path), text_digest=digest, behind=0)
            return path.name if path != before else None

    def _follow(self) -> None:
        """The text files that are not what she has in the app, for example after a second text was called off."""
        for id in self._store.behind():
            self._catch_up(id)

    def typing(self, on: bool) -> None:
        """The page has words that are not saved yet. Closing the window waits for them."""
        self._typing = bool(on)

    def export(self, id: int, kind: str) -> dict:
        """A Word, PDF or subtitle copy beside the text file. Never over a copy that she changed herself."""
        if kind not in export.KINDS:
            raise ValueError(kind)
        file = self._store.file(id)
        try:
            parts = [p.words for p in self._edited(id)[0]]
            data = subtitles.srt(parts) if kind == "srt" else export.make(kind, file["name"], output.lines(parts))
            with self._writing:
                path, digest = output.write(data, Path(file["text_path"]).parent, file["name"],
                                            self._store.exported(id, kind), f".{kind}")
                self._store.save_export(id, kind, path, digest)
        except export.NoBrowser:
            return {"error": "no_browser"}
        except OSError as error:
            log.warning("recording %d: no %s: %s", id, kind, type(error).__name__)
            return {"error": "not_written"}
        system.show_in_folder(path)
        return {"name": path.name}

    def playable(self, id: int) -> str | None:
        """For formats the window can't play, make a small copy that it can."""
        copy = self._folder / "listen" / f"{id}.ogg"
        if not copy.exists():
            copy.parent.mkdir(exist_ok=True)
            try:
                audio.shrink(Path(self._store.file(id)["path"]), copy, kbps=32)
            except (AudioError, OSError):
                return None
        return copy.as_uri()

    def loudness(self, id: int) -> list[float] | None:
        """How loud each part is, for a text from before the worker kept that. Takes seconds, once. None: can't be read."""
        with self._drawing:
            loud = self._store.shape(id)
            if loud is None:
                try:
                    loud = audio.shape(audio.loudness_of(Path(self._store.file(id)["path"])))
                except (AudioError, OSError) as error:
                    log.warning("recording %d: no drawing: %s", id, type(error).__name__)
                    return None
                self._store.save_shape(id, loud)
            return loud

    def open_text(self, id: int) -> bool:
        return self._with_text(id, system.open_file)

    def show_text(self, id: int) -> bool:
        return self._with_text(id, system.show_in_folder)

    def _with_text(self, id: int, action) -> bool:
        self._catch_up(id)
        path = Path(self._store.file(id)["text_path"])
        if not path.exists():
            return False
        action(path)
        return True

    def open_folder(self) -> bool:
        """False if it isn't there yet. It is made with the first text."""
        folder = self._text_folder()
        if not folder.is_dir():
            return False
        system.open_file(folder)
        return True

    # Settings

    def _language_of_setup(self) -> str:
        """The setup asked for a language. The menus begin with it, until she chooses one here."""
        try:
            said = (self._folder / "language").read_text(encoding="utf-8").strip()
        except (OSError, ValueError):
            return "fa"
        return said if said in ("fa", "en") else "fa"

    def set_language(self, language: str) -> None:
        """The language of the menus. Transcripts are Persian and stay as they are."""
        if language not in ("fa", "en"):
            raise ValueError(language)
        self._store.set("language", language)

    def choose_folder(self) -> bool:
        """False if nothing can be written there. Better to hear it now than after an hour of work."""
        import webview

        now = self._text_folder()
        start = next((str(p) for p in (now, *now.parents) if p.is_dir()), "")
        chosen = self._window.create_file_dialog(webview.FileDialog.FOLDER, directory=start)
        if not chosen:
            return True
        folder = Path(chosen if isinstance(chosen, str) else chosen[0])
        test = folder / f".roonevis-{uuid.uuid4().hex}"
        try:  # not `tempfile`: on Windows it tries again two billion times when a folder is closed
            os.close(os.open(test, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            test.unlink()
        except OSError:
            return False
        self._store.set("text_folder", str(folder))
        self._solved("folder")
        return True

    def choose_model(self, name: str) -> bool:
        """Another model for this computer. Not in the middle of work: the worker and our measuring use the current one."""
        if name not in models.offered():
            raise ValueError(name)
        if self._store.get("running", False) or self._runner.alive() or self._measuring or self._download is not None:
            return False
        self._store.set("local_model", name)
        self._download_failed = False
        self._use_model()
        return True

    def _solved(self, *kinds: str) -> None:
        """She fixed what the work was waiting for, so the message goes. Nothing starts by itself."""
        hold = self._store.get("hold")
        if hold and hold["kind"] in kinds and not self._store.get("running", False):
            self._store.set("hold", None)

    def set_place(self, place: str) -> None:
        """What is selected first when she has recordings to write. It sends nothing: that still takes her click."""
        if place not in ("local", "online"):
            raise ValueError(place)
        self._store.set("place", place)

    def set_follow(self, on: bool) -> None:
        """Whether the text goes along with the sound while she listens."""
        self._store.set("follow", bool(on))

    def credit(self) -> dict:
        """What is left on the key, asked now. Only the key is sent."""
        engine = engines.make("online", self._folder, self._tuning, self._demo)
        try:
            return {"left": None, "used": None, "problem": None, **(engine.credit() or {"problem": "not_told"})}
        except EngineError as error:
            return {"left": None, "used": None, "problem": error.kind}

    def save_key(self, key: str) -> bool:
        if not key.strip():
            return False
        engines.save_key(key.strip())
        self._service = None
        if not self._whose_key():
            return False
        self._solved("no_key", "bad_key")
        return True

    def forget_key(self) -> None:
        engines.forget_key()
        self._service = None

    # About, and new versions

    def open_link(self, what: str) -> None:
        """Only our own links, by name: the page can't send her anywhere else."""
        if what not in LINKS:
            raise ValueError(what)
        system.open_link(LINKS[what])

    def _keep_looking(self) -> None:
        """For as long as the window is open. Without internet it asks again a little later."""
        updates.clean(self._folder)
        while True:
            time.sleep(LOOK_AGAIN if self._look() else LOOK_AGAIN_OFFLINE)

    def _look(self) -> bool:
        try:
            self._update = updates.newest()
        except OSError as error:
            log.info("no answer about a new version: %s", error)
            return False
        self._newest = self._update is None
        return True

    def _at_work(self) -> bool:
        return self._store.get("running", False) or self._runner.alive() or self._download is not None

    def update(self) -> bool:
        """Fetch the new version, close the window and install it. False in the middle of work: that goes first."""
        update = self._update
        if update is None or self._arriving is not None:
            return True
        if self._at_work():
            return False
        self._arriving, self._update_failed = 0.0, False

        def progress(part: float) -> None:
            self._arriving = part

        def work() -> None:
            try:
                setup = updates.fetch(update, self._folder, progress)
                if not self._at_work():  # or she started something meanwhile, and presses again afterwards
                    self._setup = setup
                    self._close()
            except OSError as error:
                log.warning("the new version did not arrive: %s", error)
                self._update_failed = True
            finally:
                self._arriving = None

        threading.Thread(target=work, daemon=True).start()
        return True

    # Getting the local engine ready

    def get_model(self) -> None:
        if self._download is not None:
            return
        self._download, self._download_failed, self._download_unwanted = 0.0, False, False
        folder, package = models.place(self._folder, self._tuning), self._package

        def progress(part: float) -> None:
            if self._download_unwanted:
                raise DownloadStopped
            self._download = part

        def work() -> None:
            try:
                package.download(folder, progress)
            except DownloadStopped:
                for half in folder.glob("*.part"):
                    half.unlink(missing_ok=True)
            except OSError as error:
                log.warning("model download failed: %s", error)
                self._download_failed = True
            finally:
                self._download = None

        threading.Thread(target=work, daemon=True).start()

    def stop_model(self) -> None:
        self._download_unwanted = True

    def measure(self) -> None:
        """Time one minute of noise. This kind of model takes equally long for any sound."""
        if self._measuring:
            return
        self._measuring = True

        def work() -> None:
            try:
                engine = engines.make("local", self._folder, self._tuning, self._demo)
                noise = np.random.default_rng(0).normal(0, 0.05, 20 * audio.RATE).astype(np.float32)
                engine.hear(noise, 0.0)  # the first run is slower
                began = time.monotonic()
                for _ in range(3):
                    engine.hear(noise, 0.0)
                heard = 60 * self._tuning.core_max / self._tuning.model_window  # context is heard twice
                self._store.set("speed", heard / (time.monotonic() - began))
            except Exception:
                log.exception("measuring failed")
                self._store.set("speed", 0.0)
            finally:
                self._measuring = False

        threading.Thread(target=work, daemon=True).start()
