"""What the panel can ask for. Every public method here can be called from JavaScript.

The panel asks for `state()` once a second and draws it. All other methods are her actions.
No method here changes a recording, and none sends anything anywhere except `start("online")`.
"""

import json
import logging
import threading
import time
from pathlib import Path

import numpy as np

from .. import __version__, audio, engines, output, system, tuning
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
        self._tuning = tuning.load(folder)
        self._package = shenava.package(self._tuning.local_model)
        if self._store.get("speed_of") != self._tuning.local_model:  # the speed we know is another model's
            self._store.set("speed", None)
            self._store.set("speed_of", self._tuning.local_model)
        self._download: float | None = None
        self._download_failed = False
        self._download_unwanted = False
        self._measuring = False
        self._key: bool | None = None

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
                      "download_failed": self._download_failed},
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

    def transcript(self, id: int) -> dict | None:
        result = self._store.result(id)
        if not result:
            return None
        words, marks = result
        parts = output.paragraphs(words, self._tuning)
        shown, used = [], 0
        for index, part in enumerate(parts):
            until = parts[index + 1][0].start if index + 1 < len(parts) else float("inf")
            mine = []
            while used < len(marks) and marks[used].start < until:
                mine.append(marks[used])
                used += 1
            runs = pick_out(part, mine)
            tail = [m for m in mine if m.start >= part[-1].end]
            runs += [{"text": "", "at": m.start, "reason": m.reason} for m in tail]
            shown.append({"start": part[0].start, "runs": runs})
        if not parts:
            shown = [{"start": m.start, "runs": [{"text": "", "at": m.start, "reason": m.reason}]} for m in marks]
        file = self._store.file(id)
        source = Path(file["path"])
        return {"id": id, "name": file["name"], "seconds": file["duration"], "paragraphs": shown,
                "sound": source.as_uri() if source.exists() else None,
                "text_exists": Path(file["text_path"]).exists()}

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

    def choose_folder(self) -> None:
        import webview

        chosen = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        if chosen:
            self._store.set("text_folder", str(chosen[0]))

    def set_cap(self, dollars: float) -> None:
        dollars = float(dollars)
        if not 0 <= dollars <= 1000:
            raise ValueError("cap")
        self._store.set("cap", dollars)

    def save_key(self, key: str) -> bool:
        if not key.strip():
            return False
        system.save_key("elevenlabs", key.strip())
        self._key = None
        return self._has_key()

    def forget_key(self) -> None:
        system.forget_key("elevenlabs")
        self._key = None

    # Getting the local engine ready

    def get_model(self) -> None:
        if self._download is not None:
            return
        self._download, self._download_failed, self._download_unwanted = 0.0, False, False
        folder = shenava.place(self._folder, self._tuning)

        def progress(part: float) -> None:
            if self._download_unwanted:
                raise DownloadStopped
            self._download = part

        def work() -> None:
            try:
                self._package.download(folder, progress)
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
