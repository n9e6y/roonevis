# PyInstaller: one folder with Python and every library in it. `installer/build.ps1` runs it.
# A folder and not one file: that would unpack itself at every start, which is slow and looks suspicious to antivirus.
import sys
from importlib import metadata
from pathlib import Path

from PyInstaller.utils.hooks import collect_dynamic_libs

here = Path(SPECPATH)
root = here.parent
engine = root / "src" / "roonevis" / "engines" / "lib"  # made by native/tinyasr/build.py. Without it, stop here.
if not any(engine.glob("*tinyasr*")):
    raise SystemExit("Run native/tinyasr/build.py first")
web = root / "src" / "roonevis" / "panel" / "web"


def licences():
    """What the libraries ask us to pass on."""
    found = [(str(root / "LICENSE"), "licences/roonevis")]
    found += [(str(root / "native" / "tinyasr" / name), "licences/tinyasr") for name in ("LICENSE", "LICENSE-EXCEPTION.md", "README.md")]
    for package in metadata.distributions():
        for file in package.files or []:
            if file.name.upper().startswith(("LICENSE", "LICENCE", "COPYING", "NOTICE")) and file.locate().exists():
                found.append((str(file.locate()), f"licences/{package.name}"))
    return found


a = Analysis(
    [str(here / "start.py")],
    pathex=[str(root / "src")],
    binaries=[*collect_dynamic_libs("sherpa_onnx"), *((str(file), "roonevis/engines/lib") for file in engine.iterdir())],
    datas=[(str(web), "roonevis/panel/web"), *licences()],
    excludes=["roonevis.engines.demo", "tkinter", "pytest", "onnx"],  # without the pretend engines there is no demo
)
code = PYZ(a.pure)
icon = str(here / "roonevis.ico") if sys.platform == "win32" else None
window = EXE(code, a.scripts, exclude_binaries=True, name="Roonevis", console=False, icon=icon, upx=False)
tool = EXE(code, a.scripts, exclude_binaries=True, name="roonevis-tool", console=True, icon=icon, upx=False)
COLLECT(window, tool, a.binaries, a.datas, name="Roonevis", upx=False)
