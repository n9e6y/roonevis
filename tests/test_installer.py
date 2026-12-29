"""What we can check about the installer without Windows. The rest happens in .github/workflows/installer.yml."""

import runpy
import sys
from pathlib import Path

import pytest

from roonevis import cli
from roonevis.engines import shenava
from roonevis.tuning import Tuning

INSTALLER = Path(__file__).parents[1] / "installer"


def test_setup_fetches_the_same_model_as_the_app():
    made = runpy.run_path(str(INSTALLER / "facts.py"))["facts"]()
    model = shenava.package(Tuning().local_model)
    for name, (_, checksum) in model.files.items():
        assert f"AddIfMissing('{name}', '{model.source}{name}', '{checksum}');" in made["downloads.iss"]
        assert f'"{{tmp}}\\{name}"; DestDir: "{{localappdata}}\\Roonevis\\models\\{Tuning().local_model}"' in made["files.iss"]
    assert model.source.startswith("https://huggingface.co/"), "from its makers, not from us"


@pytest.mark.parametrize("command", [["panel", "--demo"], ["transcribe", "a.wav", "--demo"]])
def test_the_installed_app_has_no_demo(command, monkeypatch, capsys):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "argv", ["roonevis", *command])
    with pytest.raises(SystemExit) as end:
        cli.main()
    assert end.value.code == 2 and "--demo" in capsys.readouterr().err
