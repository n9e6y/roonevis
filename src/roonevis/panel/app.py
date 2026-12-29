"""The window. All logic lives in `api.py`, so this file stays small."""

import json
import logging
import threading
import time
from pathlib import Path

from .. import system
from ..worker import start_logging
from .api import Api

log = logging.getLogger("roonevis")
WEB = Path(__file__).parent / "web"


def open_panel(folder: Path, demo: bool = False) -> int:
    import webview
    from webview.dom import DOMEventHandler

    lock = system.Lock(folder / "panel.lock")
    if not lock.take():
        system.tell("رونویس همین حالا باز است.")
        return 1
    start_logging(folder)
    api = Api(folder, demo)
    # Maximised, because Windows may place a smaller window partly off a small screen. The size is for when she undoes that.
    window = webview.create_window("رونویس", (WEB / "index.html").as_uri(), js_api=api, maximized=True,
                                   width=1180, height=620, min_size=(960, 600), background_color="#FFFFFF")
    api._window = window

    def dropped(event) -> None:
        files = event["dataTransfer"]["files"]
        paths = [f["pywebviewFullPath"] for f in files if f.get("pywebviewFullPath")]
        if paths:
            window.run_js("window.adding(true)")
            answer = api.add(paths)
            window.evaluate_js(f"window.added({json.dumps(answer)})")

    def connect_drop() -> None:
        # Only this side of pywebview learns the full path of a dropped file.
        window.dom.document.events.dragover += DOMEventHandler(lambda _: None, True, True, debounce=500)
        window.dom.document.events.drop += DOMEventHandler(dropped, True, True)

    window.events.loaded += connect_drop
    closing = False

    def finish_typing() -> None:
        nonlocal closing
        window.run_js("saveEdits()")
        until = time.monotonic() + 5
        while api._typing and time.monotonic() < until:
            time.sleep(0.05)
        closing = True
        window.destroy()

    def before_closing() -> bool:
        """False keeps the window open for a moment, until the last words she typed are saved."""
        nonlocal closing
        api._runner.pause()
        if closing or not api._typing:
            return True
        if not saving.is_alive():
            saving.start()
        return False

    saving = threading.Thread(target=finish_typing, daemon=True)
    window.events.closing += before_closing
    api._close = finish_typing
    if not demo:
        threading.Thread(target=api._keep_looking, daemon=True).start()
    webview.start()
    lock.release()  # she may open the window again while the worker finishes
    # Let the worker save its piece, or receive an answer that is already paid for.
    api._runner.finish()
    if api._setup:  # only now: the setup replaces the files that the worker uses
        try:
            system.run_setup(api._setup)
        except OSError as error:
            log.warning("the setup of the new version did not start: %s", error)
            system.tell("نسخهٔ تازه نصب نشد. رونویس را دوباره باز کنید. همه‌چیز سر جایش است.")
    return 0
