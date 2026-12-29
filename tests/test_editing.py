"""Her corrections: nothing she typed is lost, nothing the engine wrote is lost, and her own files are left alone."""

import io
import os
import random
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import pytest

from roonevis import editing, export, output, system
from roonevis.model import Mark, Word
from roonevis.panel.api import Api

WORDS = [Word("سلام", 0, 1), Word("بچه‌ها", 1, 2), Word("خوبید", 2, 3), Word("امروز", 10, 11), Word("ریاضی", 11, 12)]
MARKS = [Mark(1, 2, "unsure"), Mark(5, 8, "unwritten"), Mark(11, 12, "unsure")]
BREAKS = [0, 3]


def texts(parts):
    return [" ".join(w.text for w in p.words) for p in parts]


def test_what_she_typed_is_what_she_gets_and_other_words_keep_their_times():
    parts, left = editing.apply(WORDS, MARKS, BREAKS, {0: "سلام بچه‌های خوب خوبید"})
    assert texts(parts) == ["سلام بچه‌های خوب خوبید", "امروز ریاضی"]
    assert (parts[0].words[0], parts[0].words[-1]) == (WORDS[0], WORDS[2])
    assert left == MARKS[1:], "she corrected the first doubtful place, not the others"


def test_a_missing_word_typed_in_a_gap_settles_the_gap():
    _, left = editing.apply(WORDS, MARKS, BREAKS, {0: "سلام بچه‌ها خوبید بله ممنون"})
    assert left == [MARKS[0], MARKS[2]]


def test_a_small_addition_never_hides_unheard_speech():
    words = [Word("سلام", 0, 1), Word("خوبید", 1, 3), Word("امروز", 600, 601)]
    marks = [Mark(5, 8, "unwritten"), Mark(100, 160, "unwritten"), Mark(400, 405, "unwritten"), Mark(700, 760, "unwritten")]
    for typed in ({0: "سلام خوبید بله"}, {0: "سلام خوبید ."}, {0: "سلام خب خوبید"}, {1: "امروز بله"}, {1: "پس امروز"}):
        assert editing.apply(words, marks, [0, 2], typed)[1] == marks
    assert editing.apply(words, marks, [0, 2], {1: "امروز " + "واژه " * 40})[1] == marks[:3], "a minute of words fills the minute"
    assert editing.apply(WORDS, MARKS, BREAKS, {0: "سلام بچه‌ها خوبید ."})[1] == MARKS


def test_replacing_two_words_keeps_the_mark_in_the_pause_between_them():
    words, pause = [Word("یک", 0, 1), Word("دو", 9, 10)], Mark(3, 7, "unwritten")
    assert editing.apply(words, [pause], [0], {0: "سه چهار"})[1] == [pause]


def test_a_place_she_dealt_with_herself_is_gone_and_the_others_stay():
    assert editing.apply(WORDS, MARKS, BREAKS, {}, {1}) == ([*editing.apply(WORDS, MARKS, BREAKS, {})[0]], MARKS[1:])
    words, marks = [Word("یک", 0, 1), Word("دو", 90, 91)], [Mark(5, 8, "damaged"), Mark(20, 80, "unwritten")]
    parts, left = editing.apply(words, marks, [0], {0: "یک نو دو"}, {20})
    assert left == marks[:1], "one word can't fill a minute, but she said which place she meant"
    assert 20 <= parts[0].words[1].start < parts[0].words[1].end <= 80, "so the word is there, and not in the other place"


def test_writing_much_in_one_place_leaves_the_other_place_in_the_same_pause():
    words, marks = [Word("یک", 0, 1), Word("دو", 40, 41)], [Mark(2, 8, "damaged"), Mark(12, 30, "unwritten")]
    assert editing.apply(words, marks, [0], {0: "یک " + "نو " * 14 + "دو"}, {2})[1] == marks[1:]


def test_dealing_with_one_place_never_hides_another_also_among_repeated_words():
    dice = random.Random(3)
    for _ in range(4000):
        words, marks, at = [], [], 0.0
        for _ in range(dice.randrange(2, 9)):
            words.append(Word(dice.choice("اب"), at, at + 0.8))
            if dice.random() < 0.3:
                marks.append(Mark(at, at + 0.8, "unsure"))
            at += 1
            if dice.random() < 0.3:
                long = dice.choice([1.5, 6])
                marks.append(Mark(at, at + long, "unwritten"))
                at += long + 0.2
        if not marks:
            continue
        mine = dice.choice(marks)
        new = dice.choice([[], ["ت"], ["ا"], ["ب", "ا"]])
        typed = [w.text for w in words if w.end <= mine.start] + new + [w.text for w in words if w.start >= mine.end]
        parts, left = editing.apply(words, marks, [0], {0: " ".join(typed)}, {mine.start})
        assert left == [m for m in marks if m != mine], (words, marks, mine, typed)
        assert [w.text for w in parts[0].words] == typed


def test_a_paragraph_can_be_split_and_emptied():
    parts, _ = editing.apply(WORDS, [], BREAKS, {0: "سلام\n\nبچه‌ها خوبید\n", 1: "  "})
    assert texts(parts) == ["سلام", "بچه‌ها خوبید", ""] and [p.of for p in parts] == [0, 0, 1]
    assert [p.start for p in parts] == [0, 1, 10]
    assert output.as_text([p.words for p in parts]) == "سلام\n\nبچه‌ها خوبید\n"


def test_any_change_comes_out_exactly_and_times_never_go_back():
    dice = random.Random(1)
    for _ in range(400):
        words = [Word(dice.choice("ابپت"), i, i + 0.8) for i in range(12)]
        typed = {of: dice.choice([" ", "\n"]).join(dice.choice("ابپتث") for _ in range(dice.randrange(9))) for of in (0, 1, 2) if dice.random() < 0.7}
        parts, _ = editing.apply(words, [], [0, 4, 8], typed)
        for of in range(3):
            mine = [w.text for p in parts if p.of == of for w in p.words]
            assert mine == (typed[of].split() if of in typed else [w.text for w in words[of * 4 : of * 4 + 4]])
        starts = [w.start for p in parts for w in p.words]
        assert starts == sorted(starts)


@pytest.fixture
def api(tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr("roonevis.system.show_in_folder", shown.append)
    api = Api(tmp_path, demo=True)
    api.shown = shown
    (tmp_path / "a.wav").write_bytes(b"x" * 100)
    id, _ = api._store.add(tmp_path / "a.wav", 12)
    parts = output.paragraphs(WORDS, api._tuning)
    path, digest = output.write(output.as_text(parts).encode(), tmp_path / "texts", "a")
    api._store.finish(id, "x", WORDS, MARKS, [], path, digest)
    api.id, api.text = id, tmp_path / "texts" / "a.txt"
    return api


def test_an_edit_reaches_the_file_the_screen_and_the_count_and_can_be_undone(api, tmp_path):
    before = api.text.read_text("utf-8")
    answer = api.edit(api.id, 0, "سلام بچه‌های خوبم خوبید")
    assert not answer["text"]["behind"] and answer["other"] is None and answer["text"]["edited"]
    assert api.text.read_text("utf-8") == "سلام بچه‌های خوبم خوبید\n\nامروز ریاضی\n"
    assert api._store.file(api.id)["marks"] == 2
    again = Api(tmp_path, demo=True).transcript(api.id)  # after a restart
    assert again == answer["text"]
    assert [w.text for w in api._store.result(api.id)[0]] == [w.text for w in WORDS], "the engine's words stay"
    assert not api.restore(api.id)["text"]["edited"]
    assert api.text.read_text("utf-8") == before and api._store.file(api.id)["marks"] == 3
    assert list((tmp_path / "texts").iterdir()) == [api.text]


def marks_on_screen(text):
    return [r["at"] for p in text["paragraphs"] for r in p["runs"] if r["at"] is not None]


def test_a_place_can_be_ticked_and_unticked_without_touching_the_text(api, tmp_path):
    before = api.text.read_text("utf-8")
    answer = api.heard(api.id, 5)  # sound without words: only noise
    assert marks_on_screen(answer["text"]) == [1, 11] and answer["text"]["edited"] and api._store.file(api.id)["marks"] == 2
    assert Api(tmp_path, demo=True).transcript(api.id) == answer["text"], "also after a restart"
    assert api._store.result(api.id)[1] == MARKS, "the engine's marks stay, so nothing is hidden for good"
    api.heard(api.id, 5)  # twice is the same as once
    assert marks_on_screen(api.heard(api.id, 5, False)["text"]) == [1, 5, 11]
    api.heard(api.id, 11)
    assert marks_on_screen(api.restore(api.id)["text"]) == [1, 5, 11] and not api.transcript(api.id)["edited"]
    assert api.text.read_text("utf-8") == before
    with pytest.raises(ValueError):
        api.heard(api.id, 6)


def test_every_counted_place_is_on_the_screen_also_inside_a_bigger_one(api):
    marks = [Mark(0, 3, "repeat"), Mark(1.5, 2, "unwritten"), Mark(10, 12, "repeat"), Mark(11.2, 11.5, "unwritten")]
    file = api._store.file(api.id)
    api._store.finish(api.id, "x", WORDS, marks, [], Path(file["text_path"]), file["text_digest"])
    shown = marks_on_screen(api.transcript(api.id))
    assert sorted(shown) == [m.start for m in marks]


def test_a_tick_makes_no_second_file_beside_one_she_changed(api):
    api.text.write_text("متن خودم", "utf-8")
    assert api.heard(api.id, 1)["other"] is None and list(api.text.parent.iterdir()) == [api.text]
    assert api.edit(api.id, 1, "امروز فیزیک")["other"] == "a (2).txt"


def test_a_tick_does_not_forget_that_the_file_is_behind(api, monkeypatch):
    def locked(*_):
        raise PermissionError

    with monkeypatch.context() as m:
        m.setattr(os, "replace", locked)
        api.edit(api.id, 0, "سلام")
        assert api.heard(api.id, 11)["text"]["behind"]
    assert not api.heard(api.id, 5)["text"]["behind"] and api.text.read_text("utf-8").startswith("سلام\n")


def test_typing_back_the_same_words_is_no_edit(api):
    api.edit(api.id, 0, "چیز دیگر")
    assert not api.edit(api.id, 0, " سلام  بچه‌ها خوبید")["text"]["edited"]
    with pytest.raises(ValueError):
        api.edit(api.id, 7, "x")


def test_a_file_she_changed_in_another_program_is_left_alone(api):
    api.text.write_text("متن خودم", "utf-8")
    assert api.edit(api.id, 1, "امروز فیزیک")["other"] == "a (2).txt"
    assert api.text.read_text("utf-8") == "متن خودم"
    assert api.edit(api.id, 1, "امروز شیمی")["other"] is None, "from now on the second one is ours"
    assert (api.text.parent / "a (2).txt").read_text("utf-8").endswith("امروز شیمی\n")


@pytest.mark.parametrize("again", [
    lambda api, folder: api.transcript(api.id), lambda api, folder: api.open_text(api.id), lambda api, folder: Api(folder, demo=True)])
def test_a_file_that_was_locked_gets_the_edit_later(api, tmp_path, monkeypatch, again):
    monkeypatch.setattr("roonevis.system.open_file", lambda _: None)
    def locked(*_):
        raise PermissionError

    with monkeypatch.context() as m:
        m.setattr(os, "replace", locked)
        assert api.edit(api.id, 0, "سلام")["text"]["behind"]
        assert api.transcript(api.id)["behind"] and api.transcript(api.id)["paragraphs"][0]["runs"][0]["text"] == "سلام"
    assert api.text.read_text("utf-8").startswith("سلام بچه")
    again(api, tmp_path)
    assert api.text.read_text("utf-8").startswith("سلام\n") and not api._store.file(api.id)["behind"]


def test_a_crash_after_writing_the_file_makes_no_second_one(api, tmp_path, monkeypatch):
    def crash(*_, **__):
        raise RuntimeError

    with monkeypatch.context() as m:
        m.setattr(api._store, "update", crash)
        with pytest.raises(RuntimeError):
            api.edit(api.id, 0, "سلام")
    Api(tmp_path, demo=True)
    assert api.edit(api.id, 0, "درود")["other"] is None and list(api.text.parent.iterdir()) == [api.text]


def words_in(data: bytes) -> list[str]:
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    body = ElementTree.fromstring(zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml"))
    return ["".join(t.text for t in p.iter(f"{w}t")) for p in body.iter(f"{w}p")]


def test_word_holds_every_word_also_strange_ones():
    odd = ["تابع f(x) < 3 & y > 2، نسخهٔ Windows 11 است.", "با\x07زنگ"]
    assert words_in(export.docx("درس <۱>", odd)) == ["درس <۱>", odd[0], "بازنگ"]
    assert export.docx("a", odd) == export.docx("a", odd)


def test_a_word_copy_follows_her_corrections_but_never_replaces_hers(api):
    folder = api.text.parent
    api.edit(api.id, 0, "سلام دوستان")
    assert api.export(api.id, "docx") == {"name": "a.docx"} and api.shown == [folder / "a.docx"]
    assert words_in((folder / "a.docx").read_bytes()) == ["a", "سلام دوستان", "امروز ریاضی"]
    api.edit(api.id, 0, "سلام همه")
    assert api.export(api.id, "docx") == {"name": "a.docx"}
    (folder / "a.docx").write_bytes(b"hers")
    assert api.export(api.id, "docx") == {"name": "a (2).docx"} and (folder / "a.docx").read_bytes() == b"hers"
    with pytest.raises(ValueError):
        api.export(api.id, "doc")


def test_pdf_without_a_browser_says_so(api, monkeypatch):
    monkeypatch.setattr(system, "browser", lambda: None)
    assert api.export(api.id, "pdf") == {"error": "no_browser"} and not api.shown


@pytest.mark.skipif(not system.browser(), reason="no Edge or Chrome here")
def test_a_real_pdf(api):
    assert api.export(api.id, "pdf") == {"name": "a.pdf"}
    data = (api.text.parent / "a.pdf").read_bytes()
    assert data.startswith(b"%PDF") and b"/FontFile" in data


class Window:
    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def create_file_dialog(self, kind, directory=""):
        self.asked.append(directory)
        return self.answers.pop(0)


def test_the_folder_is_the_real_one_she_picked(api, tmp_path):
    pytest.importorskip("webview")
    mine = tmp_path / "نوشته‌های من"
    mine.mkdir()
    api._window = Window([str(mine)], None, [str(tmp_path / "gone")])
    api._store.set("hold", {"kind": "folder", "engine": "local"})
    assert api.choose_folder() and api.state()["folder"] == str(mine) and api.state()["hold"] is None
    assert api.choose_folder() and api.state()["folder"] == str(mine), "she closed the question"
    assert not api.choose_folder() and api.state()["folder"] == str(mine)
    assert Path(api._window.asked[1]) == mine and not list(mine.iterdir())


def test_a_closed_folder_is_refused_at_once(api, tmp_path, monkeypatch):
    pytest.importorskip("webview")
    tries = []

    def closed(*_):
        tries.append(1)
        raise PermissionError

    api._window = Window([str(tmp_path)])
    monkeypatch.setattr(os, "open", closed)
    assert not api.choose_folder() and len(tries) == 1


def test_another_model_can_be_picked_but_not_during_work(api, tmp_path, monkeypatch):
    from roonevis.engines import tinyasr
    from roonevis.worker import Worker

    monkeypatch.setattr(tinyasr, "LIBRARY", Path(__file__))  # this copy of the source may not have built it
    api._use_model()

    names = [m["name"] for m in api.state()["local"]["models"]]
    assert api.state()["local"]["model"] == names[0] == "tinyasr"
    while api.state()["local"]["measuring"]:
        pass
    api._store.set("speed", 12.0)
    assert api.choose_model(names[1])
    assert api._store.get("speed") is None and api._tuning.local_model == names[1]
    assert api.state()["local"]["title"] == "Shenava"
    assert Worker(tmp_path, demo=True).tuning.local_model == names[1], "the worker uses it too"
    api._store.set("running", True)
    assert not api.choose_model(names[0]) and api._tuning.local_model == names[1]
    with pytest.raises(ValueError):
        api.choose_model("whisper")


def test_a_new_key_takes_the_wrong_key_message_away_and_sends_nothing(api, monkeypatch):
    keys = {}
    monkeypatch.setattr(system, "save_key", keys.__setitem__)
    monkeypatch.setattr(system, "read_key", keys.get)
    for kind in ("bad_key", "no_key"):
        api._store.set("hold", {"kind": kind, "engine": "online"})
        assert not api.save_key("  ") and api._store.get("hold")
        assert api.save_key(" abc ") and keys == {"elevenlabs": "abc"}
        assert api._store.get("hold") is None and not api._store.get("running", False)
