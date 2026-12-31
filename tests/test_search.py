"""Finding words in all texts: the ways one Persian word is written, her corrections, and nothing left out silently."""

import time

import pytest

from roonevis import search
from roonevis.model import Word
from roonevis.panel.api import Api


def found(query: str, text: str) -> list[str]:
    words = text.split()
    looked = search.pattern(query)
    return [search.around(words, hit)[1] for hit in search.find(looked, search.fold(words))]


@pytest.mark.parametrize("query, text, words", [
    ("میکنه", "او می‌کنه و می کنه و میکنه", ["می‌کنه", "می کنه", "میکنه"]),
    ("می کنه", "او می‌کنه و می کنه و میکنه", ["می‌کنه", "می کنه", "میکنه"]),
    ("نمی‌شه", "پس نمی شه؟ نمیشه.", ["نمی شه؟", "نمیشه."]),
    ("کتاب", "کتاب‌ها، کتابخانه و مکتاب و «کتاب»", ["کتاب‌ها،", "کتابخانه", "«کتاب»"]),
    ("کتابها", "کتاب ها و کتاب‌ها", ["کتاب ها", "کتاب‌ها"]),
    ("كتابي", "کتابی", ["کتابی"]),
    ("قران", "قرآن", ["قرآن"]),
    ("مسئله", "مسأله مسئله", ["مسئله"]),
    ("۱۲", "سال 12 و ۱۲ و ١٢", ["12", "۱۲", "١٢"]),
    ("dna", "این DNA است", ["DNA"]),
    ("سرعت متوسط", "سرعت، متوسط و سرعت . متوسط", ["سرعت، متوسط", "سرعت . متوسط"]),
    ("درس", "در سال نو درس بخوان", ["درس"]),
    ("رود", "می‌رود", ["می‌رود"]),
    ("a.b(", "a.b( ab", ["a.b(", "ab"]),
    # «می» with a gap is the beginning of a verb, and many nouns begin with the same letters
    ("میز", "می‌زند می زنم میز میزها", ["میز", "میزها"]),
    ("میدان", "می‌دانیم می دانند میدان", ["میدان"]),
    ("می‌دان", "میدانی می‌دانیم", ["می‌دانیم"]),
    ("نمیدونم", "نمی‌دونم نمی دونم", ["نمی‌دونم", "نمی دونم"]),
    # a half-space typed, a space in the text
    ("به‌عنوان", "به عنوان مثال به‌عنوان", ["به عنوان", "به‌عنوان"]),
    ("این‌که", "این که این‌که اینکه این کهنه", ["این که", "این‌که", "اینکه"]),
    ("رفته‌ام", "رفته ام رفته امروز", ["رفته ام"]),
    ("کتاب‌ها", "کتاب هادی کتابهای کتاب های", ["کتابهای", "کتاب های"]),
    ("جلسه", "ریاضی_جلسه_۳", ["ریاضی_جلسه_۳"]),
])
def test_one_word_written_in_several_ways(query, text, words):
    assert found(query, text) == words


def test_too_little_to_look_for():
    assert search.pattern("") is None and search.pattern(" . ") is None and search.pattern("و") is None


@pytest.fixture
def api(tmp_path):
    api = Api(tmp_path, demo=True)
    yield api
    api._runner.finish()


def add(api, tmp_path, name: str, text: str) -> int:
    (tmp_path / f"{name}.wav").write_bytes(name.encode() * 50)
    id, _ = api._store.add(tmp_path / f"{name}.wav", 600)
    path = tmp_path / f"{name}.txt"
    path.write_bytes(text.encode())
    from roonevis import output
    api._store.finish(id, "x", [Word(t, i * 2, i * 2 + 1) for i, t in enumerate(text.split())], [], [], path, output.digest(text.encode()))
    return id


def test_every_text_is_searched_also_after_the_list_was_cleared(api, tmp_path):
    one, two = add(api, tmp_path, "یک", "امروز نورون را می بینیم"), add(api, tmp_path, "دو", "نورون نورون")
    api.clear_finished()
    assert not api.state()["files"]
    answer = api.search("نورون")
    assert [(f["id"], f["count"]) for f in answer["found"]] == [(two, 2), (one, 1)]
    assert answer["found"][1]["hits"] == [{"at": 2, "until": 2, "before": "امروز", "words": "نورون", "after": "را می بینیم"}]
    assert api.transcript(one), "and it can be opened"
    assert api.search("و")["found"] is None and api.search("نبود")["found"] == []


def test_the_time_is_the_one_the_page_has(api, tmp_path):
    id = add(api, tmp_path, "یک", "یک دو سه")
    api._store.db.execute("UPDATE results SET words=?", ('[["یک", 0.123, 1, null], ["دو سه", 1.001, 2.004, null]]',))
    times = [t for p in api.transcript(id)["paragraphs"] for r in p["runs"] for t in r["times"]]
    assert [api.search(q, id)["found"][0]["hits"][0]["at"] for q in ("یک", "دو", "سه")] == times


def test_corrections_are_found_and_what_she_removed_is_not(api, tmp_path):
    id = add(api, tmp_path, "یک", "امروز دورون را ببینیم")
    assert api.search("دورون")["found"]
    api.edit(id, 0, "امروز نورون را ببینیم")
    assert not api.search("دورون")["found"]
    assert api.search("نورون")["found"][0]["hits"][0]["at"] == 2
    api.restore(id)
    assert api.search("دورون")["found"] and not api.search("نورون")["found"]


def test_only_some_places_are_sent_at_first_and_the_number_says_so(api, tmp_path):
    id = add(api, tmp_path, "یک", "نورون " * 40)
    first = api.search("نورون")["found"][0]
    assert first["count"] == 40 and len(first["hits"]) == 5
    assert len(api.search("نورون", id)["found"][0]["hits"]) == 40


def test_a_name_is_found_and_a_text_that_is_being_written_again_is_counted(api, tmp_path):
    one, two = add(api, tmp_path, "فیزیک ۱", "سلام"), add(api, tmp_path, "فیزیک ۲", "سلام")
    assert api._store.write_again(two, "online")
    answer = api.search("فیزیک 1")
    assert [(f["id"], f["named"], f["count"]) for f in answer["found"]] == [(one, True, 0)]
    assert answer["busy"] == 1


def test_a_second_text_that_is_not_in_use_is_counted(api, tmp_path):
    from roonevis import output
    id = add(api, tmp_path, "یک", "سلام دورون")
    assert api.search("نبود") == {"found": [], "busy": 0, "aside": 0}
    api._store.write_again(id, "online")
    api._store.finish(id, "y", [Word("سلام", 0, 1)], [], [], tmp_path / "یک.txt", output.digest(b"y"))
    assert api.search("دورون") == {"found": [], "busy": 0, "aside": 1}
    api.switch_text(id, "local")
    assert api.search("دورون")["found"][0]["count"] == 1


def test_a_correction_in_the_same_moment_is_not_kept_under_the_old_text(api, tmp_path, monkeypatch):
    id = add(api, tmp_path, "یک", "امروز دورون")
    said = api._said

    def slow(which):
        monkeypatch.setattr(api, "_said", said)
        api.edit(id, 0, "امروز نورون")
        return said(which)

    monkeypatch.setattr(api, "_said", slow)
    api.search("نورون")
    api.restore(id)
    assert api.search("دورون")["found"] and not api.search("نورون")["found"]


def test_a_hundred_hours_are_searched_quickly(api, tmp_path):
    text = " ".join(["واژه"] * 12_000 + ["نورون"])
    for n in range(20):
        add(api, tmp_path, f"درس {n}", text + f" {n}")
    began = time.monotonic()
    assert len(api.search("نورون")["found"]) == 20
    first = time.monotonic() - began
    began = time.monotonic()
    api.search("نورون")
    print("first", first, "again", time.monotonic() - began)
    assert first < 6 and time.monotonic() - began < 3
