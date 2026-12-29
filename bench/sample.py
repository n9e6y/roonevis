"""Hear the recordings in bench/audio with the app's own model, and keep the result as the sample for looking at the panel.

    uv run python bench/sample.py

`roonevis panel --demo` and the browser preview (ui/) then show these instead of an invented lesson.
The result goes to bench/hyps/sample.json, which git ignores: it holds the words of real people. Never shipped.
"""

import json
import os
import tempfile
from pathlib import Path

from local_models import DATA, HYPS, ROOT  # it also makes the app importable
from roonevis import engines
from roonevis.model import to_rows
from roonevis.panel.api import Api
from roonevis.worker import Worker

OUT = HYPS / "sample.json"


def main() -> None:
    sample = []
    with tempfile.TemporaryDirectory() as folder:
        api = Api(Path(folder))
        store = api._store
        store.set("text_folder", str(Path(folder) / "texts"))
        api.add([str(ROOT / "bench" / "audio")])
        store.set("running", True)
        Worker(Path(folder), make=lambda choice, _, tuning, demo: engines.make(choice, DATA, tuning)).run()
        for file in store.files():
            if file["state"] != "done":
                print(f"{file['name']}: {file['state']} {file['error'] or ''} {store.get('hold') or ''}")
                continue
            words, marks = store.result(file["id"])
            text = api.transcript(file["id"])
            sample.append({"path": file["path"], "name": file["name"], "seconds": file["duration"], "marks": len(marks),
                           "words": to_rows(words), "paragraphs": text["paragraphs"], "loud": text["loud"]})
            print(f"{file['name']}: {len(words)} words, {len(marks)} marks")
        store.close()
    if sample:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        part = OUT.with_suffix(".part")
        part.write_text(json.dumps(sample, ensure_ascii=False), encoding="utf-8")
        os.replace(part, OUT)
        print(OUT)


if __name__ == "__main__":
    main()
