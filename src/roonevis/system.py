"""Everything that differs between Windows and other systems: folders, sleep, priority, locks, the key store."""

import contextlib
import ctypes
import os
import subprocess
import sys
import uuid
from pathlib import Path

WINDOWS = sys.platform == "win32"
KEY_SERVICE = "Roonevis"


def data_folder() -> Path:
    given = os.environ.get("ROONEVIS_HOME")
    if given:
        folder = Path(given)
    elif WINDOWS:
        folder = Path(os.environ["LOCALAPPDATA"]) / "Roonevis"
    else:
        folder = Path.home() / ".local" / "share" / "Roonevis"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def documents_folder() -> Path:
    """The real Documents folder. On many laptops OneDrive has moved it."""
    if WINDOWS:

        class GUID(ctypes.Structure):
            _fields_ = [("a", ctypes.c_byte * 16)]

        guid = GUID()
        guid.a[:] = [b if b < 128 else b - 256 for b in uuid.UUID("FDD39AD0-238F-46AF-ADB4-6C85480369C7").bytes_le]
        found = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(found)) == 0:
            path = Path(found.value)
            ctypes.windll.ole32.CoTaskMemFree(found)
            return path
    return Path.home() / "Documents"


def texts_folder() -> Path:
    """Where the texts go until she chooses another folder."""
    return documents_folder() / "roonevis"


@contextlib.contextmanager
def awake():
    """Stop Windows from falling asleep by itself. Closing the lid still sleeps."""
    if not WINDOWS:
        yield
        return
    continuous, system_required = 0x80000000, 0x00000001
    ctypes.windll.kernel32.SetThreadExecutionState(continuous | system_required)
    try:
        yield
    finally:
        ctypes.windll.kernel32.SetThreadExecutionState(continuous)


def lower_priority() -> None:
    """Let her keep using the laptop while it works."""
    if WINDOWS:
        kernel32 = ctypes.windll.kernel32
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        kernel32.SetPriorityClass(ctypes.c_void_p(kernel32.GetCurrentProcess()), 0x00004000)
    else:
        with contextlib.suppress(OSError):
            os.nice(10)


def on_battery() -> bool:
    if not WINDOWS:
        return False

    class Status(ctypes.Structure):
        _fields_ = [("ac", ctypes.c_byte), ("flag", ctypes.c_byte), ("percent", ctypes.c_byte),
                    ("saver", ctypes.c_byte), ("left", ctypes.c_ulong), ("full", ctypes.c_ulong)]

    status = Status()
    return bool(ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status))) and status.ac == 0


class Lock:
    """Held by one process at a time. The system releases it if the process dies."""

    def __init__(self, path: Path):
        self.path = path
        self.handle = None

    def take(self) -> bool:
        handle = open(self.path, "a+b")
        try:
            if WINDOWS:
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return False
        self.handle = handle
        return True

    def release(self) -> None:
        if self.handle:
            self.handle.close()
            self.handle = None


def read_key(name: str) -> str | None:
    given = os.environ.get(f"ROONEVIS_{name.upper()}_KEY")  # for the bake-off and tests
    if given:
        return given
    import keyring

    try:
        return keyring.get_password(KEY_SERVICE, name)
    except keyring.errors.KeyringError:
        return None


def save_key(name: str, key: str) -> None:
    import keyring

    keyring.set_password(KEY_SERVICE, name, key)


def forget_key(name: str) -> None:
    import keyring

    with contextlib.suppress(keyring.errors.KeyringError):
        keyring.delete_password(KEY_SERVICE, name)


def tell(text: str) -> None:
    """A small system message, for the few moments without a window."""
    if WINDOWS:
        ctypes.windll.user32.MessageBoxW(None, text, "رونویس", 0x40 | 0x100000 | 0x80000)  # info, right to left
    else:
        print(text)


def open_file(path: Path) -> None:
    if WINDOWS:
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


def open_link(address: str) -> None:
    """In her own browser."""
    import webbrowser

    webbrowser.open(address)


def run_setup(setup: Path) -> None:
    """Install over this app without a question, and open it again (`Updating` in setup.iss). We must end right after."""
    kernel32 = ctypes.windll.kernel32
    kernel32.SetDllDirectoryW(None)  # what PyInstaller set for us must not reach the setup, nor the new version it opens
    clean = {name: value for name, value in os.environ.items() if not name.upper().startswith("_PYI")}
    subprocess.Popen([str(setup), "/SILENT", "/NORESTART", "/LOG", "/UPDATE=1"], env=clean, cwd=setup.parent)


def show_in_folder(path: Path) -> None:
    if WINDOWS:
        subprocess.Popen(f'explorer /select,"{path}"')
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)])
    else:
        open_file(path.parent)


def no_console() -> dict:
    """For a helper program: without it, a black window flashes up on Windows."""
    return {"creationflags": 0x08000000} if WINDOWS else {}


def browser() -> str | None:
    """A browser that can print to PDF without a window. Edge comes with Windows 10 and 11."""
    import shutil

    given = os.environ.get("ROONEVIS_BROWSER")  # for tests
    if given:
        return given if Path(given).exists() else None
    if WINDOWS:
        roots = [os.environ[n] for n in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA") if n in os.environ]
        places = [Path(root) / app for app in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe")
                  for root in roots]
    elif sys.platform == "darwin":
        places = [Path(f"/Applications/{app}.app/Contents/MacOS/{app}") for app in ("Microsoft Edge", "Google Chrome", "Chromium")]
    else:
        return next(filter(None, map(shutil.which, ("microsoft-edge", "google-chrome", "chromium"))), None)
    return next((str(p) for p in places if p.exists()), None)


def describe() -> dict[str, str]:
    """What the builder needs to know about a laptop. Nothing here is sent anywhere."""
    import platform
    import shutil

    facts = {"system": platform.platform(), "processor": platform.processor() or "unknown",
             "logical processors": str(os.cpu_count())}
    if WINDOWS:
        def ask(query: str) -> str:
            done = subprocess.run(["powershell", "-NoProfile", "-Command", query], capture_output=True, text=True,
                                  creationflags=0x08000000)
            return ", ".join(line.strip() for line in done.stdout.splitlines() if line.strip()) or "unknown"

        facts["processor"] = ask("(Get-CimInstance Win32_Processor).Name")
        facts["real cores"] = ask("(Get-CimInstance Win32_Processor).NumberOfCores")
        facts["memory (GB)"] = ask("[math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB,1)")
        facts["graphics"] = ask("(Get-CimInstance Win32_VideoController).Name")
    else:
        facts["memory (GB)"] = f"{os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / 2**30:.1f}"
    import keyring

    facts["key store"] = keyring.get_keyring().name
    facts["free disk (GB)"] = f"{shutil.disk_usage(data_folder()).free / 2**30:.0f}"
    return facts
