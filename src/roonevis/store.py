"""The only source of truth. The panel and the worker meet here and nowhere else.

A recording moves through: waiting, preparing, writing, done. Or it ends as failed or unknown.
"unknown" means that we sent it to an online service and never learned whether it was charged.
"""

import contextlib
import hashlib
import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import NamedTuple

from .model import Mark, Word, from_rows, to_rows

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY, path TEXT NOT NULL, name TEXT NOT NULL, fingerprint TEXT NOT NULL UNIQUE,
    duration REAL NOT NULL, engine TEXT NOT NULL DEFAULT 'local', state TEXT NOT NULL DEFAULT 'waiting',
    error TEXT, progress REAL NOT NULL DEFAULT 0,
    text_path TEXT, text_digest TEXT, marks INTEGER NOT NULL DEFAULT 0, hidden INTEGER NOT NULL DEFAULT 0,
    behind INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS pieces (
    file INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE, number INTEGER NOT NULL,
    start REAL NOT NULL, end REAL NOT NULL, words TEXT, engine TEXT, PRIMARY KEY (file, number));
CREATE TABLE IF NOT EXISTS results (
    file INTEGER PRIMARY KEY REFERENCES files(id) ON DELETE CASCADE, engine TEXT NOT NULL,
    words TEXT NOT NULL, marks TEXT NOT NULL, seams TEXT NOT NULL, place TEXT);
CREATE TABLE IF NOT EXISTS versions (
    file INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE, place TEXT NOT NULL, engine TEXT NOT NULL,
    words TEXT NOT NULL, marks TEXT NOT NULL, seams TEXT NOT NULL, breaks TEXT, texts TEXT, heard TEXT NOT NULL,
    doubts INTEGER NOT NULL, PRIMARY KEY (file, place));
CREATE TABLE IF NOT EXISTS edits (
    file INTEGER PRIMARY KEY REFERENCES files(id) ON DELETE CASCADE, breaks TEXT NOT NULL, texts TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS heard (
    file INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE, at REAL NOT NULL, PRIMARY KEY (file, at));
CREATE TABLE IF NOT EXISTS exports (
    file INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE, kind TEXT NOT NULL,
    path TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY (file, kind));
CREATE TABLE IF NOT EXISTS shapes (
    file INTEGER PRIMARY KEY REFERENCES files(id) ON DELETE CASCADE, loud TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY, file INTEGER, name TEXT NOT NULL, service TEXT NOT NULL, dollars REAL NOT NULL,
    state TEXT NOT NULL, month TEXT NOT NULL, reply TEXT, start REAL, end REAL, sound_from REAL);
CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


# An upload whose answer never came. Answers to other parts of the recording settle nothing.
LOST = ("(SELECT file FROM requests AS lost WHERE state IN ('sent', 'unknown') AND NOT EXISTS "
        "(SELECT 1 FROM requests AS got WHERE got.file=lost.file AND got.state='done' "
        "AND (got.start IS NULL OR got.start=lost.start)))")


def fingerprint(path: Path) -> str:
    """Recognise a recording by its content, even if it was renamed. Reads at most 3 MB."""
    size = path.stat().st_size
    digest = hashlib.sha256(str(size).encode())
    with open(path, "rb") as file:
        for at in (0, size // 2, max(0, size - 2**20)):
            file.seek(at)
            digest.update(file.read(2**20))
    return digest.hexdigest()


class Answer(NamedTuple):
    rows: list[sqlite3.Row]
    rowcount: int
    lastrowid: int

    def fetchone(self) -> sqlite3.Row | None:
        return self.rows[0] if self.rows else None

    def fetchall(self) -> list[sqlite3.Row]:
        return self.rows


class Connection:
    """One connection, one thread at a time. The panel answers every click on a new thread, and threads that use a
    connection at the same moment get each other's counts and transactions."""

    def __init__(self, path: Path):
        self.lock = threading.RLock()
        self.raw = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=False)
        self.raw.row_factory = sqlite3.Row

    def execute(self, sql: str, values=()) -> Answer:
        with self.lock:
            done = self.raw.execute(sql, values)
            return Answer(done.fetchall(), done.rowcount, done.lastrowid)

    @contextlib.contextmanager
    def together(self):
        """All of it or nothing, and no other thread or process in between."""
        with self.lock:
            self.raw.execute("BEGIN IMMEDIATE")
            try:
                yield
                self.raw.execute("COMMIT")
            except BaseException:
                if self.raw.in_transaction:
                    self.raw.execute("ROLLBACK")
                raise

    def close(self) -> None:
        with self.lock:
            self.raw.close()


class Store:
    def __init__(self, folder: Path):
        self.folder = folder
        self.db = Connection(folder / "roonevis.sqlite")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")  # survive a power cut, not only a crash
        self.db.execute("PRAGMA foreign_keys=ON")
        for table in filter(str.strip, SCHEMA.split(";")):
            self.db.execute(table)
        with self.db.together():  # made before 27 December 2026, when a piece didn't say who heard it
            if "engine" not in [c["name"] for c in self.db.execute("PRAGMA table_info(pieces)").fetchall()]:
                self.db.execute("ALTER TABLE pieces ADD COLUMN engine TEXT")
            if "behind" not in [c["name"] for c in self.db.execute("PRAGMA table_info(files)").fetchall()]:
                self.db.execute("ALTER TABLE files ADD COLUMN behind INTEGER NOT NULL DEFAULT 0")
            if "place" not in [c["name"] for c in self.db.execute("PRAGMA table_info(results)").fetchall()]:
                self.db.execute("ALTER TABLE results ADD COLUMN place TEXT")
                self.db.execute("UPDATE results SET place=(SELECT engine FROM files WHERE id=file)")
            if "start" not in [c["name"] for c in self.db.execute("PRAGMA table_info(requests)").fetchall()]:
                for column in ("start", "end", "sound_from"):  # before 29 December 2026 every request was a whole recording
                    self.db.execute(f"ALTER TABLE requests ADD COLUMN {column} REAL")

    def close(self) -> None:
        self.db.close()

    # Settings

    def get(self, name: str, default=None):
        row = self.db.execute("SELECT value FROM settings WHERE name=?", (name,)).fetchone()
        return json.loads(row["value"]) if row else default

    def set(self, name: str, value) -> None:
        self.db.execute("INSERT INTO settings VALUES (?, ?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",
                        (name, json.dumps(value, ensure_ascii=False)))

    # Recordings

    def add(self, path: Path, duration: float) -> tuple[int, bool]:
        """Returns the id, and whether it is new to her list. The same content is never added twice."""
        mark = fingerprint(path)
        row = self.db.execute("SELECT id, state, hidden FROM files WHERE fingerprint=?", (mark,)).fetchone()
        if row:
            returns = bool(row["hidden"]) and row["state"] != "done"
            if returns:
                self.update(row["id"], name=path.stem)
            # A failed one gets another chance, on this computer: adding a recording is never a choice for online.
            self.db.execute("UPDATE files SET path=?, hidden=0 WHERE id=?", (str(path), row["id"]))
            if row["state"] == "failed":
                self.bring_here(row["id"])
            return row["id"], returns
        done = self.db.execute("INSERT INTO files (path, name, fingerprint, duration) VALUES (?, ?, ?, ?)",
                               (str(path), path.stem, mark, duration))
        return done.lastrowid, True

    def file(self, id: int) -> sqlite3.Row:
        return self.db.execute("SELECT * FROM files WHERE id=?", (id,)).fetchone()

    def files(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM files WHERE hidden=0 ORDER BY id").fetchall()

    def update(self, id: int, **values) -> None:
        names = ", ".join(f"{name}=?" for name in values)
        self.db.execute(f"UPDATE files SET {names} WHERE id=?", (*values.values(), id))

    def remove(self, id: int) -> bool:
        """Take a recording off the list. Never one that is being worked on.

        We hide it and keep the row. A deleted id would go to the next recording, together with the sound and
        the paid answer stored under it. And if this one returns, its paid answer is still found.
        """
        with self.db.together():
            if place := self.place(id):  # it was being written a second time. That is off, and the text she has stays.
                removed = self.db.execute("UPDATE files SET state='done', engine=?, progress=1, error=NULL "
                                          "WHERE id=? AND state IN ('waiting', 'failed')", (place, id)).rowcount > 0
            else:
                removed = self.db.execute("UPDATE files SET hidden=1, engine='local', progress=0 "
                                          "WHERE id=? AND state IN ('waiting', 'failed')", (id,)).rowcount > 0
            if removed:
                self.forget_pieces(id)
        return removed

    def hide_finished(self) -> None:
        self.db.execute("UPDATE files SET hidden=1 WHERE state='done'")

    def next_waiting(self) -> sqlite3.Row | None:
        """`only` holds the recordings this run is about. None is all of them."""
        only = self.get("only")
        waiting = self.db.execute("SELECT * FROM files WHERE state='waiting' AND hidden=0 ORDER BY id").fetchall()
        return next((file for file in waiting if only is None or file["id"] in only), None)

    def rest(self) -> bool:
        """Nothing is left, so work ends. Looked at and noted in one go: a click in between must not be forgotten."""
        with self.db.together():
            if self.next_waiting():
                return False
            self.set("running", False)
            return True

    def claim(self, file: sqlite3.Row) -> bool:
        """Begin with a recording, unless she moved or removed it since the worker looked."""
        return self.db.execute("UPDATE files SET state='preparing', error=NULL WHERE id=? AND engine=? "
                               "AND state='waiting' AND hidden=0", (file["id"], file["engine"])).rowcount > 0

    def choose_engine(self, engine: str, only: list[int] | None = None) -> int:
        """Move waiting recordings, all or `only` these. One that is partly written stays where it started.

        One that was sent before, and whose answer never came, may already be paid for. It never goes online along
        with the others: it becomes "unknown" again, so that she is asked. Only `settle` sends it a second time.
        Of a recording sent in parts, every part counts by itself: the answers to the others settle nothing.
        """
        free = "state='waiting' AND hidden=0 AND id NOT IN (SELECT file FROM pieces WHERE words IS NOT NULL)"
        if only is not None:
            free += f" AND id IN ({','.join(str(int(id)) for id in only)})"
        if engine == "online":  # one that she has from there already, and is having written here now, stays here
            free += " AND NOT (engine='local' AND id IN (SELECT file FROM results))"
        with self.db.together():
            if engine == "online":
                self.db.execute(f"UPDATE files SET state='unknown' WHERE {free} AND engine<>'online' AND id IN {LOST}")
            moved = self.db.execute(f"UPDATE files SET progress=CASE engine WHEN ? THEN progress ELSE 0 END, engine=? "
                                    f"WHERE {free}", (engine, engine)).rowcount
            self._use_what_is_there()
            return moved

    def bring_here(self, id: int) -> None:
        """Put one back in line, on this computer. What was answered online is no progress here."""
        with self.db.together():
            self.db.execute("UPDATE files SET state='waiting', progress=CASE engine WHEN 'local' THEN progress ELSE 0 END, "
                            "engine='local', error=NULL WHERE id=?", (id,))
            self._use_what_is_there()

    def _use_what_is_there(self) -> None:
        """One that waits for a place it already has a text from is done."""
        self.db.execute("UPDATE files SET state='done', progress=1, error=NULL WHERE state='waiting' "
                        "AND engine=(SELECT place FROM results WHERE file=files.id)")

    def recover(self) -> None:
        """After a crash. Only the worker calls this, while it holds the lock."""
        with self.db.together():
            # Upload finished, answer never saved: it may have been charged.
            self.db.execute("UPDATE files SET state='unknown' WHERE state<>'done' AND id IN "
                            "(SELECT file FROM requests WHERE state='sent')")
            self.db.execute("UPDATE requests SET state='unknown' WHERE state='sent'")
            # Upload never finished: not charged.
            self.db.execute("UPDATE requests SET state='refused' WHERE state='sending'")
            self.db.execute("UPDATE files SET state='waiting' WHERE state IN ('preparing', 'writing')")

    # Pieces

    def save_plan(self, id: int, pieces: list[tuple[float, float]]) -> None:
        with self.db.together():
            for number, (start, end) in enumerate(pieces):
                self.db.execute("INSERT INTO pieces (file, number, start, end) VALUES (?, ?, ?, ?)", (id, number, start, end))

    def pieces(self, id: int) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM pieces WHERE file=? ORDER BY number", (id,)).fetchall()

    def last_heard(self, id: int) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM pieces WHERE file=? AND words IS NOT NULL ORDER BY number DESC LIMIT 1",
                               (id,)).fetchone()

    def save_piece(self, id: int, number: int, words: list[Word], progress: float, engine: str | None = None) -> None:
        with self.db.together():
            self.db.execute("UPDATE pieces SET words=?, engine=? WHERE file=? AND number=?",
                            (json.dumps(to_rows(words), ensure_ascii=False), engine, id, number))
            self.db.execute("UPDATE files SET progress=? WHERE id=?", (progress, id))

    def forget_pieces(self, id: int) -> None:
        self.db.execute("DELETE FROM pieces WHERE file=?", (id,))

    # Results

    def finish(self, id: int, engine: str, words: list[Word], marks: list[Mark], seams: list[dict],
               text_path: Path, digest: str) -> None:
        """The text is there. One that she had from the other place is kept beside it, with her corrections."""
        with self.db.together():
            place = self.file(id)["engine"]
            if self.place(id) not in (None, place):
                self._set_aside(id)
                self.db.execute("UPDATE files SET behind=0 WHERE id=?", (id,))  # that was about the other text
            self.db.execute("INSERT OR REPLACE INTO results (file, engine, words, marks, seams, place) VALUES (?, ?, ?, ?, ?, ?)", (
                id, engine, json.dumps(to_rows(words), ensure_ascii=False),
                json.dumps([[m.start, m.end, m.reason] for m in marks]), json.dumps(seams), place))
            self.db.execute("UPDATE files SET state='done', progress=1, error=NULL, text_path=?, text_digest=?, marks=? "
                            "WHERE id=?", (str(text_path), digest, len(marks), id))

    def result(self, id: int) -> tuple[list[Word], list[Mark]] | None:
        row = self.db.execute("SELECT * FROM results WHERE file=?", (id,)).fetchone()
        if not row:
            return None
        return from_rows(json.loads(row["words"])), [Mark(*m) for m in json.loads(row["marks"])]

    def shape(self, id: int) -> list[float] | None:
        """How loud each part is, for the drawing. None for a recording finished before we kept this."""
        row = self.db.execute("SELECT loud FROM shapes WHERE file=?", (id,)).fetchone()
        return json.loads(row["loud"]) if row else None

    def save_shape(self, id: int, loud: list[float]) -> None:
        self.db.execute("INSERT OR REPLACE INTO shapes (file, loud) VALUES (?, ?)", (id, json.dumps(loud)))

    # Two texts of one recording: from this computer and from online. The one she uses is in `results`, `edits` and `heard`.

    def place(self, id: int) -> str | None:
        """Where the text she uses was written."""
        row = self.db.execute("SELECT place FROM results WHERE file=?", (id,)).fetchone()
        return row["place"] if row else None

    def others(self, id: int) -> list[str]:
        return [row["place"] for row in self.db.execute("SELECT place FROM versions WHERE file=?", (id,)).fetchall()]

    def written(self) -> frozenset[int]:
        return frozenset(row["file"] for row in self.db.execute("SELECT file FROM results").fetchall())

    def finished(self, id: int | None = None) -> list[sqlite3.Row]:
        """Every text she has, or this one, the newest first, also after she cleared the list. When a text changes, its row does."""
        return self.db.execute("SELECT id, name, duration, text_digest, place, texts FROM files JOIN results ON results.file=id "
                               "LEFT JOIN edits ON edits.file=id WHERE state='done' AND (? IS NULL OR id=?) ORDER BY id DESC", (id, id)).fetchall()

    def set_aside(self) -> int:
        """How many finished recordings have a second text that she isn't using."""
        return self.db.execute("SELECT COUNT(DISTINCT file) FROM versions JOIN files ON files.id=file WHERE state='done'").fetchone()[0]

    def write_again(self, id: int, engine: str) -> bool:
        """In line for the other place. The text she has stays in use until the new one is there."""
        with self.db.together():
            if self.file(id)["state"] != "done" or self.place(id) in (None, engine) or engine in self.others(id):
                return False
            self.forget_pieces(id)
            lost = engine == "online" and self.db.execute(f"SELECT 1 FROM files WHERE id=? AND id IN {LOST}", (id,)).fetchone()
            self.update(id, state="unknown" if lost else "waiting", engine=engine, progress=0, error=None, hidden=0)
            return True

    def swap(self, id: int, place: str) -> bool:
        """Use the other text, with the corrections she made in it. The text file has to follow."""
        with self.db.together():
            other = self.db.execute("SELECT * FROM versions WHERE file=? AND place=?", (id, place)).fetchone()
            if not other or self.file(id)["state"] != "done":
                return False
            self._set_aside(id)
            self.db.execute("DELETE FROM versions WHERE file=? AND place=?", (id, place))
            self.db.execute("INSERT OR REPLACE INTO results (file, engine, words, marks, seams, place) VALUES (?, ?, ?, ?, ?, ?)",
                            (id, other["engine"], other["words"], other["marks"], other["seams"], place))
            if other["texts"]:
                self.db.execute("INSERT INTO edits VALUES (?, ?, ?)", (id, other["breaks"], other["texts"]))
            for at in json.loads(other["heard"]):
                self.db.execute("INSERT INTO heard VALUES (?, ?)", (id, at))
            self.update(id, engine=place, marks=other["doubts"], behind=1)
            return True

    def _set_aside(self, id: int) -> None:
        now = self.db.execute("SELECT * FROM results WHERE file=?", (id,)).fetchone()
        mine = self.db.execute("SELECT * FROM edits WHERE file=?", (id,)).fetchone()
        self.db.execute("INSERT OR REPLACE INTO versions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (
            id, now["place"], now["engine"], now["words"], now["marks"], now["seams"], mine and mine["breaks"],
            mine and mine["texts"], json.dumps(sorted(self.heard(id))), self.file(id)["marks"]))
        self.db.execute("DELETE FROM edits WHERE file=?", (id,))
        self.db.execute("DELETE FROM heard WHERE file=?", (id,))

    # Her corrections. The engine's words stay in `results`.

    def edits(self, id: int) -> tuple[list[int], dict[int, str]] | None:
        """Where the engine's paragraphs begin, and what she typed instead of some of them."""
        row = self.db.execute("SELECT * FROM edits WHERE file=?", (id,)).fetchone()
        return (json.loads(row["breaks"]), {int(k): v for k, v in json.loads(row["texts"]).items()}) if row else None

    def heard(self, id: int) -> frozenset[float]:
        """The doubtful places she ticked, or said are only noise, by where they start."""
        return frozenset(row["at"] for row in self.db.execute("SELECT at FROM heard WHERE file=?", (id,)).fetchall())

    def save_edits(self, id: int, breaks: list[int], texts: dict[int, str], heard: frozenset[float], marks: int) -> None:
        with self.db.together():
            before = self.edits(id)
            if texts:
                self.db.execute("INSERT OR REPLACE INTO edits VALUES (?, ?, ?)",
                                (id, json.dumps(breaks), json.dumps(texts, ensure_ascii=False)))
            else:
                self.db.execute("DELETE FROM edits WHERE file=?", (id,))
            self.db.execute("DELETE FROM heard WHERE file=?", (id,))
            for at in heard:
                self.db.execute("INSERT INTO heard VALUES (?, ?)", (id, at))
            # Until the text file has it too. A locked file or a crash must not leave an old text there unnoticed.
            # A tick alone changes no text, so it never touches the file.
            changed = texts != (before[1] if before else {})
            self.db.execute("UPDATE files SET marks=?, behind=MAX(behind, ?) WHERE id=?", (marks, changed, id))

    def behind(self) -> list[int]:
        return [row["id"] for row in self.db.execute("SELECT id FROM files WHERE behind=1 AND state='done'").fetchall()]

    def exported(self, id: int, kind: str) -> tuple[str, str] | None:
        row = self.db.execute("SELECT path, digest FROM exports WHERE file=? AND kind=?", (id, kind)).fetchone()
        return (row["path"], row["digest"]) if row else None

    def save_export(self, id: int, kind: str, path: Path, digest: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO exports VALUES (?, ?, ?, ?)", (id, kind, str(path), digest))

    # Money. Everything counts as spent unless we know that it was not.

    def begin_request(self, id: int, name: str, service: str, dollars: float,
                      part: tuple[float, float, float] | None = None) -> int:
        """`part`: the seconds it answers for, and where the sound we send begins. None is the whole recording."""
        month = time.strftime("%Y-%m")
        return self.db.execute(
            "INSERT INTO requests (file, name, service, dollars, state, month, start, end, sound_from) "
            "VALUES (?, ?, ?, ?, 'sending', ?, ?, ?, ?)",
            (id, name, service, dollars, month, *(part or (None, None, None)))).lastrowid

    def set_request(self, request: int, state: str, reply: str | None = None) -> None:
        self.db.execute("UPDATE requests SET state=?, reply=COALESCE(?, reply) WHERE id=?", (state, reply, request))

    def was_sent(self, request: int) -> bool:
        return self.db.execute("SELECT state FROM requests WHERE id=?", (request,)).fetchone()["state"] == "sent"

    def lose_answer(self, id: int, request: int, reply: str | None = None) -> None:
        """Both at once: a crash in between would leave a recording that looks as if it was never sent."""
        with self.db.together():
            self.set_request(request, "unknown", reply)
            self.db.execute("UPDATE files SET state='unknown' WHERE id=?", (id,))

    def answers(self, id: int) -> list[sqlite3.Row]:
        """The answers we already paid for: one for the whole recording, or its parts from the beginning, without a gap."""
        paid = self.db.execute("SELECT * FROM requests WHERE file=? AND state='done' AND reply IS NOT NULL ORDER BY id DESC",
                               (id,)).fetchall()
        if whole := next((r for r in paid if r["start"] is None), None):
            return [whole]
        parts, at = [], 0.0
        while part := next((r for r in paid if r["start"] == at and r["end"] > at), None):
            parts.append(part)
            at = part["end"]
        return parts

    def doubtful_cost(self, id: int) -> float:
        """What the newest upload without an answer may have cost."""
        row = self.db.execute("SELECT dollars FROM requests WHERE file=? AND state IN ('sent', 'unknown') ORDER BY id DESC",
                              (id,)).fetchone()
        return row["dollars"] if row else 0.0

    def spent(self) -> float:
        row = self.db.execute("SELECT COALESCE(SUM(dollars), 0) FROM requests WHERE month=? AND state<>'refused'",
                              (time.strftime("%Y-%m"),)).fetchone()
        return row[0]
