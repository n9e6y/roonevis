"""The command line, for the builder. She only ever sees the panel."""

import argparse
import getpass
import multiprocessing
import sys
import time
from pathlib import Path

from . import __version__, system


def transcribe(args) -> int:
    from .panel.api import Api

    api = Api(system.data_folder(), args.demo)
    store = api._store
    before = store.get("text_folder")
    if args.out:
        store.set("text_folder", str(args.out.resolve()))
    try:
        answer = api.add([str(p.resolve()) for p in args.paths])
        for item in answer["skipped"]:
            print(f"skipped {item['name']}: {item['why']}")
        api.start(args.engine)
        while True:
            state = api.state()
            busy = next((f for f in state["files"] if f["state"] in ("preparing", "writing")), None)
            if busy:
                print(f"\r{busy['name']}: {busy['progress']:.0%}   ", end="", flush=True)
            if not state["running"] and not api._runner.alive():
                break
            time.sleep(0.5)
        print()
        for file in store.files():
            print(f"{file['state']:8} {file['name']}  {file['text_path'] or file['error'] or ''}")
        hold = store.get("hold")
        if hold:
            print(f"stopped: {hold['kind']}")
        return 0 if not hold and all(f["state"] == "done" for f in store.files()) else 1
    except KeyboardInterrupt:
        print("\npausing...")
        return 130
    finally:
        api._runner.finish()
        if args.out:
            store.set("text_folder", before)


def panel(args) -> int:
    from .panel.app import open_panel

    folder = system.data_folder()
    if args.demo:
        folder = folder / "demo"  # keep pretend texts away from real ones
        folder.mkdir(exist_ok=True)
        from .store import Store

        store = Store(folder)
        store.set("text_folder", str(folder / "texts"))
        store.close()
    return open_panel(folder, args.demo)


def check(args) -> int:
    """Everything we need to know to tune for a laptop."""
    from .engines import shenava
    from .panel.api import Api

    for name, value in system.describe().items():
        print(f"{name:20} {value}")
    api = Api(system.data_folder())
    print(f"{'threads used':20} {api._tuning.worker_threads()}")
    if not shenava.installed(system.data_folder() / "models" / "shenava"):
        print("\nThe model is not here yet. Run: roonevis get-model")
        return 1
    api.measure()
    while api._measuring:
        time.sleep(0.2)
    speed = api._store.get("speed")
    print(f"{'speed':20} {speed:.1f} times real time")
    if speed:
        print(f"{'100 hours take':20} about {100 / speed:.1f} hours")
    return 0


def get_model(args) -> int:
    from .engines import shenava

    folder = system.data_folder() / "models" / "shenava"
    shenava.download(folder, lambda part: print(f"\r{part:.0%}", end="", flush=True))
    print(f"\nready: {folder}")
    return 0


def key(args) -> int:
    if args.forget:
        system.forget_key("elevenlabs")
    else:
        system.save_key("elevenlabs", getpass.getpass("ElevenLabs key (not shown): ").strip())
    return 0


def main() -> int:
    multiprocessing.freeze_support()
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="roonevis")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(required=True)

    one = commands.add_parser("panel", help="open the window")
    one.add_argument("--demo", action="store_true", help="pretend engines: no model, no key, no real text")
    one.set_defaults(run=panel)

    one = commands.add_parser("transcribe", help="write recordings from the command line")
    one.add_argument("paths", nargs="+", type=Path)
    one.add_argument("--out", type=Path)
    one.add_argument("--engine", choices=("local", "online"), default="local")
    one.add_argument("--demo", action="store_true")
    one.set_defaults(run=transcribe)

    commands.add_parser("check", help="describe this computer and measure its speed").set_defaults(run=check)
    commands.add_parser("get-model", help="download the local model").set_defaults(run=get_model)
    one = commands.add_parser("key", help="save the online key in the system's key store")
    one.add_argument("--forget", action="store_true")
    one.set_defaults(run=key)

    args = parser.parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
