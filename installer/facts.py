"""Tells the setup program what the app already knows: its version, and where the speech model comes from.

The model is not in our installer and not on our GitHub. Setup fetches it from its makers' page, with the same fixed
version and checksums that the app itself uses.
"""

from pathlib import Path

from roonevis import __version__
from roonevis.engines import shenava
from roonevis.tuning import Tuning


def facts() -> dict[str, str]:
    name = Tuning().local_model
    model = shenava.package(name)
    folder = rf"{{localappdata}}\Roonevis\models\{name}"
    return {
        "facts.iss": "\n".join([
            f'#define AppVersion "{__version__}"',
            f'#define ModelFolder "{folder}"',
            f'#define ModelBytes "{model.size}"', ""]),
        "files.iss": "\n".join([
            f'Source: "{{tmp}}\\{file}"; DestDir: "{folder}"; Flags: external ignoreversion skipifsourcedoesntexist'
            for file in model.files] + [""]),
        "downloads.iss": "\n".join([
            f"  AddIfMissing('{file}', '{model.source}{file}', '{checksum}');"
            for file, (_, checksum) in model.files.items()] + [""]),
    }


if __name__ == "__main__":
    out = Path(__file__).parent / "build"
    out.mkdir(exist_ok=True)
    for name, text in facts().items():
        (out / name).write_text(text, encoding="utf-8")
