"""What we can check about the installer without Windows. The rest happens in .github/workflows/installer.yml."""

import re
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from roonevis import cli, system, updates
from roonevis.engines import models
from roonevis.tuning import Tuning

INSTALLER = Path(__file__).parents[1] / "installer"


def test_setup_fetches_the_same_models_as_the_app():
    made = runpy.run_path(str(INSTALLER / "facts.py"))["facts"]()
    assert Tuning().local_model in models.TITLES
    names = []
    for title in models.TITLES:
        model, folder = models.package(title), f"{{localappdata}}\\Roonevis\\models\\{title}"
        for name, (_, checksum) in model.files.items():
            assert f"AddIfMissing('{folder}', '{name}', '{model.source}{name}', '{checksum}');" in made["downloads.iss"]
            assert f'"{{tmp}}\\{name}"; DestDir: "{folder}"' in made["files.iss"]
            names.append(name)
        assert model.source.startswith("https://huggingface.co/"), "from its makers, not from us"
    assert len(names) == len(set(names)), "setup downloads them all into one folder first"


def test_setup_says_how_much_it_downloads():
    size = round(sum(models.package(name).size for name in models.TITLES) / 1e6)
    said = str(size).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
    setup = (INSTALLER / "setup.iss").read_text(encoding="utf-8-sig")
    assert f"حدود {said} مگابایت" in setup and f"about {size} MB" in setup


def test_setup_says_everything_in_both_languages():
    setup = (INSTALLER / "setup.iss").read_text(encoding="utf-8-sig")
    said = {lang: set(re.findall(rf"^{lang}\.(\w+)=.", setup, re.M)) for lang in ("fa", "en")}
    assert said["fa"] == said["en"]
    used = set(re.findall(r"CustomMessage\('(\w+)'\)", setup)) | set(re.findall(r"\{cm:(\w+)\}", setup))
    assert used and used <= said["en"]
    code = setup[setup.index("[InstallDelete]"):]
    assert not re.search("[\u0600-\u06FF]", code), "a sentence that English readers would get in Persian"


def test_the_app_starts_the_setup_as_the_setup_expects_it(monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr(system.ctypes, "windll", SimpleNamespace(kernel32=SimpleNamespace(SetDllDirectoryW=lambda _: None)), raising=False)
    monkeypatch.setattr(system.subprocess, "Popen", lambda *given, **more: asked.append((given, more)))
    monkeypatch.setenv("_PYI_ARCHIVE_FILE", "x")
    system.run_setup(tmp_path / updates.SETUP)
    ((command,), more), = asked
    assert command[0] == str(tmp_path / updates.SETUP) and "/SILENT" in command and "/UPDATE=1" in command
    assert "{param:UPDATE|0}" in (INSTALLER / "setup.iss").read_text(encoding="utf-8-sig")
    assert not [name for name in more["env"] if name.startswith("_PYI")]
    assert f"OutputBaseFilename={Path(updates.SETUP).stem}\n" in (INSTALLER / "setup.iss").read_text(encoding="utf-8-sig")


@pytest.mark.parametrize("command", [["panel", "--demo"], ["transcribe", "a.wav", "--demo"]])
def test_the_installed_app_has_no_demo(command, monkeypatch, capsys):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "argv", ["roonevis", *command])
    with pytest.raises(SystemExit) as end:
        cli.main()
    assert end.value.code == 2 and "--demo" in capsys.readouterr().err
