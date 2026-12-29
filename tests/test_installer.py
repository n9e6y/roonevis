"""What we can check about the installer without Windows. The rest happens in .github/workflows/installer.yml."""

import runpy
import sys
from pathlib import Path

import pytest

from roonevis import cli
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
    assert f"حدود {said} مگابایت" in (INSTALLER / "setup.iss").read_text(encoding="utf-8")


@pytest.mark.parametrize("command", [["panel", "--demo"], ["transcribe", "a.wav", "--demo"]])
def test_the_installed_app_has_no_demo(command, monkeypatch, capsys):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "argv", ["roonevis", *command])
    with pytest.raises(SystemExit) as end:
        cli.main()
    assert end.value.code == 2 and "--demo" in capsys.readouterr().err
