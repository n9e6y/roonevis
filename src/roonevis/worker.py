"""The background worker: takes the next waiting recording, writes it, repeats.

It runs as its own process with low priority. It learns everything from the store and reports everything there,
so killing it at any moment is safe.
"""

import errno
import json
import logging
import multiprocessing
import shutil
import time
from dataclasses import replace
from pathlib import Path

from . import audio, checks, cutting, engines, joining, output, system, tuning
from .audio import AudioError, Stopped
from .engines import EngineError, models
from .model import from_rows
from .store import Store

log = logging.getLogger("roonevis")

SPARE_DISK = 500 * 2**20
OFFLINE_RETRY = 20.0  # seconds
BUSY_WAITS = (5, 15, 45, 120)


class Hold(Exception):
    """Work can't go on for now. `kind` becomes the message she sees."""

    def __init__(self, kind: str):
        super().__init__(kind)
        self.kind = kind


class Worker:
    def __init__(self, folder: Path, demo: bool = False, make=engines.make, sleep=time.sleep):
        self.folder, self.demo, self.make, self.sleep = folder, demo, make, sleep
        self.store = Store(folder)
        self.tuning = models.chosen(self.store, tuning.load(folder))
        self.temporary = folder / "temporary"
        self.temporary.mkdir(exist_ok=True)
        self.ready: dict[str, object] = {}
        self._checked, self._stop = 0.0, False

    # Stopping

    def stopping(self) -> bool:
        """Asked very often, so look at the store at most five times a second."""
        now = time.monotonic()
        if not self._stop and now - self._checked > 0.2:
            self._checked = now
            parent = multiprocessing.parent_process()
            self._stop = not self.store.get("running", False) or (parent is not None and not parent.is_alive())
        return self._stop

    def rest(self, seconds: float) -> None:
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            if self.stopping():
                raise Stopped
            self.sleep(0.2)

    # The loop

    def run(self) -> None:
        lock = system.Lock(self.folder / "worker.lock")
        while not lock.take():
            # An earlier session is still saving, or waiting for an answer that is already paid for.
            if self.stopping():
                return
            self.sleep(0.5)
        try:
            self.store.recover()
            self.store.set("hold", None)
            with system.awake():
                while not self.stopping():
                    file = self.store.next_waiting()
                    if file:
                        self.one(file)
                    elif self.store.rest():
                        break
        except Stopped:
            pass
        finally:
            self.store.recover()
            lock.release()
            self.store.close()

    def one(self, file) -> None:
        if not self.store.claim(file):
            return
        try:
            try:
                (self.online if file["engine"] == "online" else self.local)(file)
            except OSError as error:
                if error.errno == errno.ENOSPC:
                    raise Hold("disk") from error
                raise
            self.store.set("hold", None)
        except AudioError as error:
            log.warning("recording %d can't be read: %s", file["id"], error.kind)
            self.store.update(file["id"], state="failed", error=error.kind)
            self.clean(file["id"])
        except Hold as hold:
            log.warning("on hold: %s", hold.kind)
            self.store.update(file["id"], state="waiting")
            self.store.set("hold", {"kind": hold.kind, "engine": file["engine"], "file": file["id"]})
            if hold.kind != "offline":
                self.store.set("running", False)
                raise Stopped from hold
            self.rest(OFFLINE_RETRY)
        except Unknown:
            pass  # its state says it all. Go on with the next one.
        except Stopped:
            raise
        except Exception:
            # Our own mistake. Don't let one recording block the others, and never retry it in a circle.
            log.exception("recording %d failed", file["id"])
            self.store.update(file["id"], state="failed", error="internal")

    def engine(self, choice: str):
        if choice == "online":  # made anew each time: she may have entered another key
            return self.make(choice, self.folder, self.tuning, self.demo)
        if choice not in self.ready:
            try:
                self.ready[choice] = self.make(choice, self.folder, self.tuning, self.demo)
            except EngineError as error:
                raise Hold(error.kind) from error
        return self.ready[choice]

    def decoded(self, file) -> Path:
        pcm = self.temporary / f"{file['id']}.pcm"
        if not pcm.exists():
            if shutil.disk_usage(self.temporary).free < file["duration"] * audio.RATE * 2 + SPARE_DISK:
                raise Hold("disk")
            audio.decode(Path(file["path"]), pcm, self.stopping)
            self.store.update(file["id"], duration=audio.length(pcm))
        return pcm

    # On this computer

    def local(self, file) -> None:
        id = file["id"]
        engine = self.engine("local")
        pcm = self.decoded(file)
        duration = audio.length(pcm)
        levels = audio.loudness(pcm)

        pieces = self.store.pieces(id)
        if pieces and abs(pieces[-1]["end"] - duration) > 0.001:
            # The recording changed since we made the plan. Old pieces would be wrong.
            self.store.forget_pieces(id)
            pieces = []
        if any(p["words"] is not None and p["engine"] != engine.id for p in pieces):
            # Begun with another model. A text never mixes two of them, and hearing it again costs nothing.
            log.info("recording %d starts again, with another model", id)
            self.store.forget_pieces(id)
            self.store.update(id, progress=0)
            pieces = []
        if not pieces:
            self.store.save_plan(id, cutting.plan(levels, duration, self.tuning))
            pieces = self.store.pieces(id)
        self.store.update(id, state="writing")

        began, heard = time.monotonic(), 0.0
        for piece in pieces:
            if piece["words"] is not None:
                continue
            if self.stopping():
                raise Stopped
            start = max(0.0, piece["start"] - self.tuning.context)
            end = min(duration, piece["end"] + self.tuning.context)
            words = engine.hear(audio.read(pcm, start, end), start)
            self.store.save_piece(id, piece["number"], words, piece["end"] / duration, engine.id)
            heard += piece["end"] - piece["start"]
        if heard > 120:
            self.learn_speed(heard / (time.monotonic() - began))

        rows = [(p["start"], from_rows(json.loads(p["words"]))) for p in self.store.pieces(id)]
        words, seams = joining.join_all(rows, self.tuning)
        self.finish(file, engine.id, words, levels, duration, seams, audio.damaged_spots(pcm))

    def learn_speed(self, factor: float) -> None:
        before = self.store.get("speed")
        self.store.set("speed", factor if before is None else 0.5 * before + 0.5 * factor)

    # Online

    def online(self, file) -> None:
        """Send what is not answered yet: all of it at once, or in parts if the service refuses long recordings."""
        id = file["id"]
        engine = self.engine("online")  # again for each part below: she may enter another key in between
        pcm = self.decoded(file)
        duration, levels = audio.length(pcm), audio.loudness(pcm)
        parts = self.tuning.for_parts()

        def answered() -> float:
            paid = self.store.answers(id)
            return 0.0 if not paid else duration if paid[0]["start"] is None else paid[-1]["end"]

        at = answered()
        if at < duration:
            self.check_credit(engine, (duration - at) / 3600 * engine.dollars_per_hour)
        while at < duration:
            if self.stopping():
                raise Stopped
            self.store.update(id, progress=at / duration)
            engine = self.engine("online")
            if at == 0 and (engine.takes_long or duration <= parts.core_max):
                small = self.temporary / f"{id}.ogg"
                if not small.exists():
                    audio.shrink(Path(file["path"]), small, self.stopping)
                self.ask(file, engine, small)
            else:
                end = duration if engine.takes_long or duration - at <= parts.core_max \
                    else round(cutting.best_cut(levels, at, parts), 3)
                begin = max(0.0, at - parts.context)
                small = self.temporary / f"{id}.part.ogg"
                audio.clip(pcm, begin, min(duration, end + parts.context), small, self.stopping)
                self.ask(file, engine, small, (at, end, begin))
            at = answered()

        rows = []
        for answer in self.store.answers(id):
            start, begin = answer["start"] or 0.0, answer["sound_from"] or 0.0
            words = engine.read(answer["reply"])
            if all(w.timed for w in words):
                words = [replace(w, start=w.start + begin, end=w.end + begin) for w in words]
            else:
                log.warning("recording %d: an answer came without the times of its words", id)
                words = joining.spread(words, start, duration if answer["end"] is None else answer["end"])
            rows.append((start, words))
        words, seams = joining.join_all(rows, parts)
        self.finish(file, engine.id, words, levels, duration, seams, audio.damaged_spots(pcm))

    def check_credit(self, engine, dollars: float) -> None:
        """Before the first part, so that it doesn't run out in the middle of a recording. Only if the service tells us."""
        try:
            left = (engine.credit() or {}).get("left")
        except EngineError as error:
            if error.kind in ("bad_key", "no_key"):
                raise Hold(error.kind) from error
            return  # sending will show what is wrong
        if left is not None and left < dollars:
            raise Hold("no_credit")

    def ask(self, file, engine, small: Path, part: tuple[float, float, float] | None = None) -> None:
        """Send one file and save the answer."""
        id = file["id"]
        seconds = audio.probe(small)
        dollars = seconds / 3600 * engine.dollars_per_hour

        for wait in (*BUSY_WAITS, None):
            self.store.update(id, state="writing")
            request = self.store.begin_request(id, file["name"], engine.id, dollars, part)
            began = time.monotonic()
            try:
                reply = engine.send(small, lambda: self.store.set_request(request, "sent"), self.stopping)
                self.store.set_request(request, "done", reply)
                self.store.set("online_speed", seconds / max(1.0, time.monotonic() - began))
                return
            except Stopped:
                self.store.set_request(request, "refused")
                raise
            except EngineError as error:
                log.warning("online: %s", error)
                if error.charged:
                    self.store.lose_answer(id, request, error.reply)
                    raise Unknown from error
                self.store.set_request(request, "refused")
                if error.kind == "rejected":
                    raise AudioError("rejected") from error
                if error.kind != "busy" or wait is None:
                    raise Hold(error.kind) from error
                self.rest(wait)
            except Exception as error:
                if not self.store.was_sent(request):
                    raise
                log.exception("online: our own mistake after the upload")  # it may be paid for all the same
                self.store.lose_answer(id, request)
                raise Unknown from error
        raise AssertionError("unreachable")

    # Both

    def finish(self, file, engine: str, words, levels, duration, seams, damaged) -> None:
        id = file["id"]
        self.store.save_shape(id, audio.shape(levels))  # before the text: from "done" on, nothing may fail any more
        marks = checks.all_marks(words, levels, duration, seams, damaged, self.tuning)
        folder = Path(self.store.get("text_folder") or system.texts_folder())
        file = self.store.file(id)
        data = output.as_text(output.paragraphs(words, self.tuning)).encode()
        ours = (file["text_path"], file["text_digest"]) if file["text_path"] else None
        try:
            if ours and output.untouched(Path(ours[0]), ours[1]):
                # The second text of this recording. If we are stopped between the file and the database, the text she
                # keeps using must get back into the file, and the file must still count as ours.
                self.store.update(id, behind=1, text_digest=" ".join({*ours[1].split(), output.digest(data)}))
            path, digest = output.write(data, folder, file["name"], ours)
        except OSError as error:
            if error.errno == errno.ENOSPC:
                raise
            raise Hold("folder") from error
        logged = [{"at": s.at, "doubtful": s.doubtful} for s in seams if s.uncertain]
        self.store.finish(id, engine, words, marks, logged, path, digest)
        self.clean(id)
        log.info("recording %d done: %d words, %d marks, %d uncertain seams", id, len(words), len(marks), len(logged))

    def clean(self, id: int) -> None:
        for path in self.temporary.glob(f"{id}.*"):
            path.unlink(missing_ok=True)


class Unknown(Exception):
    """Sent, but no answer. She decides whether to send it again."""


def start_logging(folder: Path) -> None:
    from logging.handlers import RotatingFileHandler

    handler = RotatingFileHandler(folder / "roonevis.log", maxBytes=500_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(process)d %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)


def main(folder: str, demo: bool = False) -> None:
    """Entry point of the process."""
    start_logging(Path(folder))
    system.lower_priority()
    try:
        Worker(Path(folder), demo).run()
    except Exception:
        log.exception("the worker crashed")
        raise
