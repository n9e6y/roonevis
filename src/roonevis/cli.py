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

    folder = system.data_folder()
    if args.demo:
        folder = folder / "demo-command"  # keep pretend texts away from real ones
        folder.mkdir(exist_ok=True)
    api = Api(folder, args.demo)
    store = api._store
    before = store.get("text_folder")
    if args.out or args.demo:
        store.set("text_folder", str((args.out or folder / "texts").resolve()))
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
        from .engines.demo import real
        from .store import Store

        sample = real()
        folder = folder / ("demo-real" if sample else "demo")  # keep pretend texts away from real ones
        folder.mkdir(exist_ok=True)

        store = Store(folder)
        if not store.get("text_folder"):
            store.set("text_folder", str(folder / "texts"))
        if sample and not store.files() and Path(sample["path"]).exists():
            store.add(Path(sample["path"]), sample["seconds"])
        store.close()
    return open_panel(folder, args.demo)


def check(args) -> int:
    """Everything we need to know to tune for a laptop."""
    from .engines import models
    from .panel.api import Api

    for name, value in system.describe().items():
        print(f"{name:20} {value}")
    api = Api(system.data_folder())
    print(f"{'threads used':20} {api._tuning.worker_threads()}")
    print(f"{'local model':20} {api._tuning.local_model}")
    if not models.installed(system.data_folder(), api._tuning):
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
    """Without a name: the model the app uses. The others are only for comparing, or for `local_model` in tuning.json."""
    from . import tuning
    from .engines import models
    from .store import Store

    folder = system.data_folder()
    store = Store(folder)
    used = models.chosen(store, tuning.load(folder)).local_model
    store.close()
    if args.list:
        for name, package in models.MODELS.items():
            here = "downloaded" if package.installed(folder / "models" / name) else ""
            print(f"{'*' if name == used else ' '} {name:20} {package.size / 1e6:4.0f} MB  {here:11} {package.note}")
        print("\n* is used. Change it in the settings of the app.")
        return 0
    name = args.name or used
    if name not in models.MODELS:
        print(f"The app has no model called {name}. See: roonevis get-model --list")
        return 1
    models.package(name).download(folder / "models" / name, lambda part: print(f"\r{part:.0%}", end="", flush=True))
    print(f"\nready: {folder / 'models' / name}")
    return 0


def update(args) -> int:
    """What the button in the settings does, without the window."""
    from . import updates

    found = updates.newest()
    if not found:
        print(f"{__version__} is the newest version")
        return 0
    setup = updates.fetch(found, system.data_folder(), lambda part: print(f"\r{part:.0%}", end="", flush=True))
    print(f"\n{found.version}: {setup}")
    if updates.installs():
        system.run_setup(setup)
    return 0


def key(args) -> int:
    from . import engines

    if args.forget:
        engines.forget_key()
    else:
        engines.save_key(getpass.getpass("ElevenLabs or OpenRouter key (not shown): ").strip())
    return 0


def main() -> int:
    installed = getattr(sys, "frozen", False)  # the version she gets has no pretend engines
    multiprocessing.freeze_support()
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="roonevis")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(required=True)

    one = commands.add_parser("panel", help="open the window")
    if not installed:
        one.add_argument("--demo", action="store_true", help="pretend engines: no model, no key, a sample text")
    one.set_defaults(run=panel, demo=False)

    one = commands.add_parser("transcribe", help="write recordings from the command line")
    one.add_argument("paths", nargs="+", type=Path)
    one.add_argument("--out", type=Path)
    one.add_argument("--engine", choices=("local", "online"), default="local")
    if not installed:
        one.add_argument("--demo", action="store_true")
    one.set_defaults(run=transcribe, demo=False)

    commands.add_parser("check", help="describe this computer and measure its speed").set_defaults(run=check)
    one = commands.add_parser("get-model", help="download the local model")
    one.add_argument("name", nargs="?", help="another model than the one the app uses")
    one.add_argument("--list", action="store_true", help="show the models the app can use")
    one.set_defaults(run=get_model)
    commands.add_parser("update", help="download the newest version, and install it over an installed app").set_defaults(run=update)
    one = commands.add_parser("key", help="save the online key in the system's key store")
    one.add_argument("--forget", action="store_true")
    one.set_defaults(run=key)

    args = parser.parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
