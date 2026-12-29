"""Tells the setup program what the app already knows: its version, who made it, and where the speech models come from.

The models are not in our installer and not on our GitHub. Setup fetches them from their makers' pages, with the same
fixed versions and checksums that the app itself uses.
"""

from pathlib import Path

from roonevis import AUTHOR, AUTHOR_LINK, PROJECT_LINK, __version__
from roonevis.engines import models


def facts() -> dict[str, str]:
    wanted = [(rf"{{localappdata}}\Roonevis\models\{name}", models.package(name)) for name in models.TITLES]
    return {
        "facts.iss": "\n".join([
            f'#define AppVersion "{__version__}"',
            f'#define Author "{AUTHOR}"',
            f'#define AuthorLink "{AUTHOR_LINK}"',
            f'#define ProjectLink "{PROJECT_LINK}"',
            f'#define ModelBytes "{sum(model.size for _, model in wanted)}"', ""]),
        "files.iss": "\n".join([
            f'Source: "{{tmp}}\\{file}"; DestDir: "{folder}"; Flags: external ignoreversion skipifsourcedoesntexist'
            for folder, model in wanted for file in model.files] + [""]),
        "downloads.iss": "\n".join([
            f"  AddIfMissing('{folder}', '{file}', '{model.source}{file}', '{checksum}');"
            for folder, model in wanted for file, (_, checksum) in model.files.items()] + [""]),
    }


if __name__ == "__main__":
    out = Path(__file__).parent / "build"
    out.mkdir(exist_ok=True)
    for name, text in facts().items():
        (out / name).write_text(text, encoding="utf-8")
