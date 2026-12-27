"""A window for the builder: run the local models on a recording from bench/audio and read them side by side.

    uv run python bench/compare.py

Each model runs in models/bench/.venv through local_models.py, one after another, so their speeds are fair.
Nothing is sent anywhere. Never shipped: she must not see model names (decision 1).

There is no reference text here, so nothing below measures accuracy. It shows where the models disagree.
"""

import json
import logging
import subprocess
import sys
import threading
from collections import Counter
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "bench")]
import local_models  # noqa: E402
from roonevis.panel.api import SOUNDS  # noqa: E402
from roonevis.persian import normalise_for_scoring  # noqa: E402

AUDIO = ROOT / "bench" / "audio"
PYTHON = ROOT / "models" / "bench" / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
COMMAND = (str(PYTHON), str(ROOT / "bench" / "local_models.py"), "--live")

log = logging.getLogger("compare")


# Where the models disagree. Pure functions.


def _key(word: str) -> str:
    return normalise_for_scoring(word).replace(" ", "")


@lru_cache(maxsize=20_000)
def align(a: tuple[str, ...], b: tuple[str, ...]) -> tuple[tuple[int, int, int, int], ...]:
    """Pair equal words, in order, keeping as many letters as possible. «می کنه» equals «میکنه».

    Gives (from, to) in `a` and (from, to) in `b` for each pair.
    """
    best = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    step: dict[tuple[int, int], tuple[int, int]] = {}
    for i in range(len(a) - 1, -1, -1):
        for j in range(len(b) - 1, -1, -1):
            best[i][j], step[i, j] = max((best[i + 1][j], (1, 0)), (best[i][j + 1], (0, 1)))
            for k, m in ((1, 1), (1, 2), (2, 1), (1, 3), (3, 1)):
                if i + k <= len(a) and j + m <= len(b) and "".join(a[i : i + k]) == "".join(b[j : j + m]):
                    score = best[i + k][j + m] + sum(map(len, a[i : i + k]))
                    if score > best[i][j]:
                        best[i][j], step[i, j] = score, (k, m)
    pairs, i, j = [], 0, 0
    while i < len(a) and j < len(b):
        k, m = step[i, j]
        if k and m:
            pairs.append((i, i + k, j, j + m))
        i, j = i + k, j + m
    return tuple(pairs)


def compare(texts: list[str]) -> list[list[dict]]:
    """For each text, its words with a kind.

    "same": at least half of the other models wrote it too. "own": fewer did.
    "lacks": not in this text, but more than half of the others wrote it at this place.
    """
    shown = [text.split() for text in texts]
    keys = [tuple(k for w in words if (k := _key(w))) for words in shown]
    others = len(texts) - 1
    result = []
    for me, words in enumerate(shown):
        backing, missing = Counter(), Counter()
        spelled: dict[tuple[int, str], str] = {}
        for other, theirs in enumerate(keys):
            if other == me:
                continue
            pairs = align(keys[me], theirs)
            for a0, a1, _, _ in pairs:
                backing.update(range(a0, a1))
            places, at, seen = [], 0, 0
            for _, a1, b0, b1 in (*pairs, (0, 0, len(theirs), len(theirs))):
                places += [(at, theirs[n]) for n in range(seen, b0)]
                at, seen = a1, b1
            written = [w for w in shown[other] if _key(w)]
            left = sorted(set(range(len(theirs))) - {n for _, _, b0, b1 in pairs for n in range(b0, b1)})
            for place, n in zip(places, left):
                spelled.setdefault(place, written[n])
            missing.update(set(places))  # a model has one vote for each place and word
        lacks: dict[int, list[dict]] = {}
        for place in spelled:
            if missing[place] * 2 > others:
                lacks.setdefault(place[0], []).append({"text": spelled[place], "kind": "lacks"})
        runs, n = list(lacks.get(0, [])), 0
        for word in words:
            if not _key(word):  # a lone full stop
                runs.append({"text": word, "kind": "same"})
                continue
            runs.append({"text": word, "kind": "same" if backing[n] * 2 >= others else "own"})
            n += 1
            runs += lacks.get(n, [])
        result.append(runs)
    return result


# What the page may ask for


class Compare:
    def __init__(self, folder: Path = AUDIO, command: tuple[str, ...] = COMMAND):
        self._folder, self._command = folder, command
        self._lock = threading.Lock()
        self._process: subprocess.Popen | None = None
        self._stopping = False
        self._thread: threading.Thread | None = None
        self._job: dict | None = None  # the model at work: source, name, pieces, texts
        self._waiting: list[str] = []
        self._errors: dict[tuple[str, str], str] = {}
        self._changes = 0  # the page asks for the table again when this grows

    def setup(self) -> dict:
        return {"recordings": sorted(p.name for p in self._folder.iterdir() if p.suffix.lower() in SOUNDS)
                if self._folder.exists() else [],
                "models": [{"name": name, "title": m.title, "note": m.note, "installed": m.installed(),
                            "get": f"To download it ({m.package.size / 1e6:.0f} MB): uv run python bench/local_models.py --get {name}"}
                           for name, m in local_models.MODELS.items()]}

    def state(self) -> dict:
        with self._lock:
            job = self._job
            return {"changes": self._changes, "running": bool(self._thread and self._thread.is_alive()),
                    "name": job and job["name"], "recording": job and job["source"].name,
                    "heard": len(job["texts"]) if job else 0, "pieces": len(job["pieces"]) if job else 0,
                    "waiting": len(self._waiting)}

    def run(self, recording: str, names: list[str]) -> None:
        source = self._source(recording)
        names = [n for n in names if local_models.MODELS[n].installed()]
        with self._lock:
            if not names or (self._thread and self._thread.is_alive()):
                return
            self._stopping, self._waiting = False, list(names)
            self._thread = threading.Thread(target=self._work, args=(source,), daemon=True)
            self._thread.start()

    def stop(self) -> None:
        """What is finished stays. The model at work keeps its earlier result, if it had one."""
        with self._lock:
            self._stopping, self._waiting = True, []
            if self._process:
                self._process.kill()

    def table(self, recording: str, names: list[str]) -> dict:
        source = self._source(recording)
        found = {name: self._result(source, name) for name in names}
        ready = [r for r in found.values() if r]
        live = next((r for r in ready if r.get("live")), None)
        pieces = (live or max(ready, key=lambda r: r["ran"]))["pieces"] if ready else []
        columns, texts = [], {}
        for name in names:
            result, model = found[name], local_models.MODELS[name]
            column = {"name": name, "title": model.title, "note": model.note, "speed": None, "state": "none",
                      "error": self._errors.get((recording, name)), "words": 0, "own": 0, "lacks": 0, "alone": 0}
            if result and result["pieces"] != pieces:
                column["state"] = "old"  # cut with other settings, so the rows don't match
            elif result:
                column.update(state="live" if result.get("live") else "ready", speed=result.get("speed"))
                texts[name] = result["texts"]
            columns.append(column)
        by_name = {c["name"]: c for c in columns}
        rows = []
        for n, (start, end) in enumerate(pieces):
            here = [name for name in texts if n < len(texts[name])]
            wrote = [name for name in here if texts[name][n].strip()]
            cells = dict(zip(here, compare([texts[name][n] for name in here])))
            for name, runs in cells.items():
                kinds = Counter(r["kind"] for r in runs)
                column = by_name[name]
                column["words"] += kinds["same"] + kinds["own"]
                if len(here) > 1:
                    column["own"] += kinds["own"]
                    column["lacks"] += kinds["lacks"]
                    column["alone"] += kinds["same"] + kinds["own"] if wrote == [name] else 0
            rows.append({"start": start, "end": end, "wrote": len(wrote), "cells": cells})
        return {"columns": columns, "rows": rows, "sound": source.as_uri()}

    # Inside

    def _source(self, recording: str) -> Path:
        if recording not in self.setup()["recordings"]:
            raise ValueError(recording)
        return self._folder / recording

    def _result(self, source: Path, name: str) -> dict | None:
        with self._lock:
            job = self._job
            if job and job["name"] == name and job["source"] == source and job["pieces"]:
                return {"live": True, "pieces": job["pieces"], "texts": list(job["texts"])}
        try:
            saved = json.loads(local_models.result_file(name, source).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return saved if saved["source"] == local_models.fingerprint(source) else None

    def _work(self, source: Path) -> None:
        while True:
            with self._lock:
                if self._stopping or not self._waiting:
                    self._job, self._changes = None, self._changes + 1
                    return
                name = self._waiting.pop(0)
                self._job = {"source": source, "name": name, "pieces": [], "texts": []}
                self._errors.pop((source.name, name), None)
                self._changes += 1
            try:
                error = self._one(source, name)
            except Exception as problem:  # one model failing must not stop the others
                log.exception("%s failed", name)
                error = str(problem)
            with self._lock:
                if error and not self._stopping:
                    self._errors[source.name, name] = error
                self._process, self._job, self._changes = None, None, self._changes + 1

    def _one(self, source: Path, name: str) -> str | None:
        """Run one model in its own process. Gives the reason if it failed."""
        with self._lock:
            if self._stopping:
                return None
            self._process = process = subprocess.Popen(
                [*self._command, str(source), name], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                encoding="utf-8", errors="replace")
        said = ""
        for line in process.stdout:
            try:
                news = json.loads(line)
                assert isinstance(news, dict)
            except (ValueError, AssertionError):  # the libraries print too
                said = line.strip() or said
                continue
            with self._lock:
                if "pieces" in news:
                    self._job["pieces"] = news["pieces"]
                else:
                    self._job["texts"].append(news["text"])
                self._changes += 1
        code = process.wait()
        return None if code == 0 else said or f"stopped with code {code}"


def main() -> None:
    import webview

    logging.basicConfig(level=logging.INFO)
    if not PYTHON.exists():
        print(f"Saved results can be read, but models can't run: {PYTHON} is missing.")
    compare_api = Compare()
    window = webview.create_window("Roonevis bench", (ROOT / "bench" / "compare.html").as_uri(), js_api=compare_api,
                                   width=1440, height=860, min_size=(960, 600), background_color="#FFFFFF")
    window.events.closing += compare_api.stop
    webview.start()


if __name__ == "__main__":
    main()
