"""Where the installed app begins. Roonevis.exe is the window and nothing else. roonevis-tool.exe is the builder's
command line, for `check` on her laptop."""

import multiprocessing
import sys
from pathlib import Path

from roonevis import cli

if __name__ == "__main__":
    multiprocessing.freeze_support()  # the worker is this same program, started again
    if Path(sys.executable).stem.lower() != "roonevis-tool":
        sys.argv[1:] = ["panel"]
    sys.exit(cli.main())
