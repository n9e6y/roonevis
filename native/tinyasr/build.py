"""Builds the TinyASR engine for this computer. Needs git and Rust.

    uv run python native/tinyasr/build.py

Fetches one fixed commit of its source, adds our function (hear.patch) and puts the library where the app looks for it.
Also writes build/tinyasr-source.zip: exactly the source of that library, which the GPL asks us to offer with it.
"""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from roonevis.engines.tinyasr import LIBRARY

HERE = Path(__file__).resolve().parent
BUILD = HERE.parents[1] / "build"
SOURCE = "https://github.com/dkaraush/tinyasr.git"
COMMIT = "8bdecc4d2bdd3eb53f3c7961372f8b102ea86dd0"
PARTS = ["/Cargo.toml", "/README.md", "/LICENSE", "/LICENSE-EXCEPTION.md", "/include/", "/src/"]  # not its 2 GB of models


def main() -> None:
    BUILD.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD, ignore_cleanup_errors=True) as folder:
        code = Path(folder) / "tinyasr"

        def git(*words: str) -> None:
            subprocess.run(["git", "-c", "core.autocrlf=false", "-C", str(code), *words], check=True)

        code.mkdir()
        git("init", "-q")
        git("remote", "add", "origin", SOURCE)
        git("sparse-checkout", "set", "--no-cone", *PARTS)
        git("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", COMMIT)
        git("checkout", "-q", "FETCH_HEAD")
        git("apply", str(HERE / "hear.patch"))
        source = Path(folder) / "source"
        shutil.copytree(code, source / "tinyasr", ignore=shutil.ignore_patterns(".git"))
        for name in ("build.py", "hear.patch", "README.md"):
            shutil.copy(HERE / name, source / f"roonevis-{name}")
        shutil.make_archive(str(BUILD / "tinyasr-source"), "zip", source)

        flags = {"RUSTFLAGS": "-C target-feature=+crt-static"} if os.name == "nt" else {}  # no Visual C++ files needed
        target = Path(folder) / "target"
        subprocess.run(["cargo", "rustc", "--release", "--features", "c-api", "--lib", "--crate-type", "cdylib",
                        "--target-dir", str(target)], cwd=code, env={**os.environ, **flags}, check=True)
        LIBRARY.parent.mkdir(exist_ok=True)
        shutil.copy(target / "release" / LIBRARY.name, LIBRARY)
    print(f"ready: {LIBRARY}")


if __name__ == "__main__":
    main()
