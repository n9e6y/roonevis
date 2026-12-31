"""Subtitles: every word once, in order, at a time when it can be read."""

import io
import random
import re

import av
import pytest
from tones import make

from roonevis import output, subtitles
from roonevis.model import Word
from roonevis.panel.api import Api

BLOCK = re.compile(r"(\d+)\n(\d+):(\d\d):(\d\d),(\d{3}) --> (\d+):(\d\d):(\d\d),(\d{3})\n(.+?)\n(?:\n|$)", re.S)


def read(data: bytes) -> list[tuple[float, float, str]]:
    found = []
    for n, *times, text in BLOCK.findall(data.decode()):
        h, m, s, ms, h2, m2, s2, ms2 = map(int, times)
        found.append((h * 3600 + m * 60 + s + ms / 1000, h2 * 3600 + m2 * 60 + s2 + ms2 / 1000, text.replace("\u200f", "")))
        assert int(n) == len(found)
    return found


def test_a_sentence_becomes_a_subtitle_at_its_time():
    words = [Word("سلام", 3661, 3661.5), Word("بچه‌ها.", 3661.5, 3662.25), Word("امروز", 3662.4, 3663), Word("رياضي", 3663, 3664)]
    assert read(subtitles.srt([words])) == [(3661, 3662.25, "سلام بچه‌ها."), (3662.4, 3664, "امروز ریاضی")]
    assert subtitles.srt([]) == b""


def test_every_word_is_there_once_and_nothing_overlaps():
    dice = random.Random(5)
    for _ in range(300):
        parts, at = [], 0.0
        for _ in range(dice.randrange(1, 6)):
            part = []
            for _ in range(dice.randrange(1, 60)):
                long = dice.choice([0, 0, 0.1, 0.4, 0.8, 9])  # 0: typed by her where there was no room
                part.append(Word("و" * dice.randrange(1, 14) + dice.choice(["", "", ".", "؟", "،"]), at, at + long))
                at += long + dice.choice([0, 0, 0.1, 1.2])
            parts.append(part)
        got = read(subtitles.srt(parts))
        assert " ".join(t for *_, t in got).split() == [w.text for p in parts for w in p]
        for (start, end, text), after in zip(got, [*got[1:], None]):
            assert end - start >= 0.999
            assert after is None or end <= after[0]
            assert text.count("\n") <= 1 and all(len(line) <= subtitles.LINE + 14 for line in text.split("\n"))


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr("roonevis.system.show_in_folder", lambda path: None)
    api = Api(tmp_path / "home", demo=True) if (tmp_path / "home").mkdir() is None else None
    make(tmp_path / "a.wav", 5)
    api.id, _ = api._store.add(tmp_path / "a.wav", 5)
    path, digest = output.write(b"x", tmp_path / "texts", "a")
    api._store.finish(api.id, "x", [Word(t, i, i + 0.5) for i, t in enumerate("یک دو سه".split())], [], [], path, digest)
    yield api
    api._runner.finish()


def test_her_corrections_are_in_it_and_her_own_file_is_left_alone(api, tmp_path):
    api.edit(api.id, 0, "یک دو تازه سه")
    file = tmp_path / "texts" / "a.srt"
    assert api.export(api.id, "srt") == {"name": "a.srt"}
    assert [t for *_, t in read(file.read_bytes())] == ["یک دو تازه سه"]
    file.write_bytes(b"hers")
    assert api.export(api.id, "srt") == {"name": "a (2).srt"} and file.read_bytes() == b"hers"


def test_a_player_can_read_it():
    words = [Word(f"واژه{i}.", i * 2, i * 2 + 1.5) for i in range(5)]
    with av.open(io.BytesIO(subtitles.srt([words])), format="srt") as file:
        packets = [p for p in file.demux() if p.size]
    assert [float(p.pts * p.time_base) for p in packets] == [0, 2, 4, 6, 8]
