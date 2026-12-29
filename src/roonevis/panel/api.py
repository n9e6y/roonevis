"""What the panel can ask for. Every public method here can be called from JavaScript.

The panel asks for `state()` once a second and draws it. All other methods are her actions.
No method here changes a recording, and none sends anything anywhere except `start("online")`.
"""

import json
import logging
import os
import threading
import time
import uuid
from pathlib import Path

import numpy as np

from .. import __version__, audio, editing, engines, export, output, system, tuning
from ..audio import AudioError
from ..engines import shenava
from ..model import Mark, Word, from_rows
from ..runner import Runner
from ..store import Store

log = logging.getLogger("roonevis")

SOUNDS = {".mp3", ".m4a", ".wav", ".ogg", ".opus", ".flac", ".aac", ".wma", ".amr", ".3gp", ".mp4", ".mkv", ".mov",
          ".webm", ".avi", ".m4b", ".aif", ".aiff"}
ONLINE_SPEED = 30.0  # times real time, until we have measured one


def pick_out(words: list[Word], marks: list[Mark]) -> list[dict]:
    """Split a paragraph into plain stretches and marked ones, in order."""
    runs: list[dict] = []
    left = list(marks)
    for word in words:
        while left and left[0].end <= word.start:
            mark = left.pop(0)
            if not (runs and runs[-1].get("at") == mark.start):
                runs.append({"text": "", "at": mark.start, "reason": mark.reason})  # nothing written here
        inside = left[0] if left and left[0].start < word.end and word.start < left[0].end else None
        at = inside.start if inside else None
        if runs and runs[-1].get("at") == at and runs[-1]["text"]:
            runs[-1]["text"] += " " + word.text
        else:
            runs.append({"text": word.text, "at": at, "reason": inside.reason if inside else None})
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
        self._typing = False
        for id in self._store.behind():
            self._catch_up(id)
        self._download: float | None = None
        self._download_failed = False
        self._download_unwanted = False
        self._measuring = False
        self._key: bool | None = None

    def _use_model(self) -> None:
        self._tuning = shenava.chosen(self._store, tuning.load(self._folder))
        self._package = shenava.package(self._tuning.local_model)
        if self._store.get("speed_of") != self._tuning.local_model:  # the speed we know is another model's
            self._store.set("speed", None)
            self._store.set("speed_of", self._tuning.local_model)

    # State

    def state(self) -> dict:
        self._runner.watch()
        store = self._store
        files = [self._describe(f) for f in store.files()]
        ready = self._demo or shenava.installed(self._folder, self._tuning)
        speed = store.get("speed")
        if ready and speed is None and not self._measuring and not store.get("running", False):
            self.measure()
        return {
            "version": __version__, "demo": self._demo, "language": store.get("language", "fa"), "files": files,
            "running": store.get("running", False), "stopping": self._runner.alive() and not store.get("running"),
            "hold": store.get("hold"), "recent": self._recent(files), "battery": system.on_battery(),
            "local": {"ready": ready, "speed": speed, "measuring": self._measuring, "download": self._download,
                      "download_failed": self._download_failed, "model": self._tuning.local_model,
                      "models": [{"name": name, "megabytes": round(package.size / 1e6),
                                  "here": self._demo or package.installed(self._folder / "models" / name)}
                                 for name, package in shenava.MODELS.items()]},
            "online": {"ready": self._demo or self._has_key(), "speed": store.get("online_speed", ONLINE_SPEED),
                       "price": 0.20, "cap": store.get("cap", 10.0), "spent": store.spent()},
            "folder": str(self._text_folder()), "home": str(self._folder),
        }

    def _describe(self, file) -> dict:
        return {"id": file["id"], "name": file["name"], "seconds": file["duration"], "engine": file["engine"],
                "state": file["state"], "progress": file["progress"], "error": file["error"],
                "marks": file["marks"]}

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
        return Path(self._store.get("text_folder") or system.documents_folder() / "رونویس")

    def _has_key(self) -> bool:
        if self._key is None:
            self._key = bool(system.read_key("elevenlabs"))
        return self._key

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
        return {"added": added, "known": known, "skipped": skipped}

    def remove(self, id: int) -> None:
        self._store.remove(id)

    def retry(self, id: int) -> None:
        """Put a failed recording back in line. On this computer: trying again is never a choice for online."""
        if self._store.file(id)["state"] == "failed":
            self._store.update(id, state="waiting", engine="local", error=None)

    def clear_finished(self) -> None:
        self._store.hide_finished()

    # Work

    def start(self, engine: str) -> None:
        """Move what is waiting to this engine and work. Choosing "online" here is her consent."""
        if engine not in ("local", "online"):
            raise ValueError(engine)
        self._store.choose_engine(engine)
        self._runner.start()

    def resume(self) -> None:
        self._runner.start()

    def pause(self) -> None:
        self._runner.pause()

    def settle(self, id: int, engine: str) -> None:
        """Her answer about a recording that may already have been paid for."""
        if self._store.file(id)["state"] == "unknown":
            self._store.update(id, state="waiting", engine=engine)
            self._runner.start()

    # Reading

    def _edited(self, id: int) -> tuple[list[editing.Part], list[Mark], list[int], dict[int, str]] | None:
        """The text with her corrections in it, the doubtful places that are left, and the corrections themselves."""
        result = self._store.result(id)
        if not result:
            return None
        words, marks = result
        breaks, texts = self._store.edits(id) or (output.breaks(words, self._tuning), {})
        return *editing.apply(words, marks, breaks, texts, self._store.heard(id)), breaks, texts

    def transcript(self, id: int) -> dict | None:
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
            runs += [{"text": "", "at": m.start, "reason": m.reason} for m in tail]
            shown.append({"of": of, "start": start, "runs": runs})
        if not parts:
            shown = [{"of": None, "start": m.start, "runs": [{"text": "", "at": m.start, "reason": m.reason}]} for m in marks]
        file = self._store.file(id)
        source = Path(file["path"])
        return {"id": id, "name": file["name"], "seconds": file["duration"], "paragraphs": shown,
                "sound": source.as_uri() if source.exists() else None, "edited": bool(texts or self._store.heard(id)),
                "behind": bool(file["behind"]),
                "text_exists": Path(file["text_path"]).exists()}

    def edit(self, id: int, of: int, text: str) -> dict:
        """What she typed in one paragraph. Saved here first, then in her text file."""
        with self._writing:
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

    def heard(self, id: int, at: float, done: bool = True) -> dict:
        """She listened to the doubtful place that starts at `at`: it is right, or only noise. False takes that back."""
        with self._writing:
            found = self._edited(id)
            if not found or at not in [m.start for m in self._store.result(id)[1]]:
                raise ValueError("no doubtful place there")
            heard = self._store.heard(id)
            return self._keep(id, found[2], found[3], heard | {at} if done else heard - {at})

    def restore(self, id: int) -> dict:
        """Back to what the engine wrote."""
        with self._writing:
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
            if not file["behind"]:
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

    def typing(self, on: bool) -> None:
        """The page has words that are not saved yet. Closing the window waits for them."""
        self._typing = bool(on)

    def export(self, id: int, kind: str) -> dict:
        """A Word or PDF copy beside the text file. Never over a copy that she changed herself."""
        if kind not in export.KINDS:
            raise ValueError(kind)
        file = self._store.file(id)
        try:
            data = export.make(kind, file["name"], output.lines([p.words for p in self._edited(id)[0]]))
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
        if name not in shenava.MODELS:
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

    def set_cap(self, dollars: float) -> None:
        dollars = float(dollars)
        if not 0 <= dollars <= 1000:
            raise ValueError("cap")
        if dollars > self._store.get("cap", 10.0):
            self._solved("cap")
        self._store.set("cap", dollars)

    def save_key(self, key: str) -> bool:
        if not key.strip():
            return False
        system.save_key("elevenlabs", key.strip())
        self._key = None
        if not self._has_key():
            return False
        self._solved("no_key", "bad_key")
        return True

    def forget_key(self) -> None:
        system.forget_key("elevenlabs")
        self._key = None

    # Getting the local engine ready

    def get_model(self) -> None:
        if self._download is not None:
            return
        self._download, self._download_failed, self._download_unwanted = 0.0, False, False
        folder, package = shenava.place(self._folder, self._tuning), self._package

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
