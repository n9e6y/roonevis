"""The promises: nothing lost, nothing repeated, nothing changed."""

import numpy as np
import pytest
from tones import ToneEngine, make

from roonevis import audio, checks, cutting, output
from roonevis.joining import join
from roonevis.model import Mark, Word
from roonevis.persian import fix_letters
from roonevis.tuning import Tuning
from roonevis.worker import Worker

T = Tuning()


def write(tmp_path, source, engine=None):
    worker = Worker(tmp_path, make=lambda *_: engine or ToneEngine())
    worker.store.set("text_folder", str(tmp_path / "texts"))
    id, _ = worker.store.add(source, audio.probe(source))
    worker.store.set("running", True)
    store = worker.store
    store_file = lambda: store.file(id)
    worker.one(store_file())
    return worker, id


@pytest.mark.parametrize("seconds", [0.2, 0.4, 17.9, 18.0, 18.1, 60, 3600])
def test_pieces_cover_everything(seconds):
    levels = np.random.default_rng(1).uniform(-60, -20, round(seconds / audio.FRAME) + 1)
    pieces = cutting.plan(levels, seconds, T)
    assert pieces[0][0] == 0 and pieces[-1][1] == seconds
    assert all(a[1] == b[0] for a, b in zip(pieces, pieces[1:]))
    assert all(0 < b - a <= T.core_max for a, b in pieces)


@pytest.mark.parametrize("case", [
    dict(seconds=0.6), dict(seconds=18.1), dict(seconds=95), dict(seconds=600, seed=3),
    dict(seconds=300, pauses=0),  # five minutes without a real pause
    dict(seconds=400, silence=(100, 300)),  # a long silence in the middle
    dict(seconds=70, speech_from=0.0),
])
def test_every_word_arrives_once(tmp_path, case):
    expected = make(tmp_path / "lesson.wav", **case)
    worker, id = write(tmp_path, tmp_path / "lesson.wav")
    words, _ = worker.store.result(id)
    assert [w.text for w in words] == expected
    assert ToneEngine.longest <= T.model_window + 0.01


def test_a_word_said_twice_across_a_cut_stays_twice():
    left = [Word("مهم", 17.2, 17.5), Word("خیلی", 17.6, 17.9), Word("خیلی", 18.1, 18.4)]
    right = [Word("خیلی", 17.62, 17.9), Word("خیلی", 18.12, 18.4), Word("خوب", 18.5, 18.8)]
    words, seam = join(left, right, 18.0, T)
    assert [w.text for w in words] == ["مهم", "خیلی", "خیلی", "خوب"]
    assert not seam.doubtful


@pytest.mark.parametrize("times", [(17.95, 18.05), (18.05, 17.95), (17.5, 17.52), (18.5, 18.47)])
def test_punctuation_at_a_cut_neither_loses_nor_repeats_a_word(times):
    left = [Word("شروع", 17.0, 17.3), Word("کنم", times[0], times[0] + 0.2)]
    right = [Word("شروع", 17.02, 17.3), Word("کنم.", times[1], times[1] + 0.2), Word("آره،", 19.5, 19.8)]
    words, seam = join(left, right, 18.0, T)
    assert [w.text.strip(".") for w in words] == ["شروع", "کنم", "آره،"]
    assert seam.uncertain and not seam.doubtful, "a full stop is logged. She doesn't have to listen for it."


def test_after_the_cut_the_signs_come_from_the_side_that_heard_on():
    left = [Word("این.", 17.5, 17.8), Word("معادله", 18.3, 18.6), Word("را.", 18.9, 19.0)]  # its sound stops here
    right = [Word("این", 17.5, 17.8), Word("معادله", 18.3, 18.6), Word("را", 18.9, 19.0), Word("حل", 19.2, 19.4)]
    words, seam = join(left, right, 18.0, T)
    assert [w.text for w in words] == ["این.", "معادله", "را", "حل"]
    assert seam.uncertain and not seam.doubtful


@pytest.mark.parametrize("one, other", [("۵", "۵٪"), ("+۵", "-۵"), ("C", "C++"), ("خانه", "خانهٔ")])
def test_a_sign_with_a_meaning_is_shown_to_her(one, other):
    words, seam = join([Word(one, 18.1, 18.4)], [Word(other, 18.12, 18.4)], 18.0, T)
    assert [w.text for w in words] == [other] and seam.doubtful
    words, seam = join([Word(one, 17.9, 18.2)], [Word(other, 17.92, 18.2)], 18.0, T)
    assert [w.text for w in words] == [one] and seam.doubtful


def test_a_repeat_is_seen_through_punctuation():
    words = [Word(t, n * 0.5, n * 0.5 + 0.4) for n, t in enumerate(["خب،", "خب", "خب،", "خب."])]
    assert [m.reason for m in checks.repeats(words)] == ["repeat"]
    dashes = [Word(t, n * 0.5, n * 0.5 + 0.4) for n, t in enumerate(["-", "،", ".", "!"])]
    assert checks.repeats(dashes) == [], "signs alone are not the same word"


def test_a_word_only_one_side_heard_is_kept_and_reported():
    left = [Word("یک", 17.0, 17.2), Word("آرام", 18.1, 18.3)]
    right = [Word("سه", 18.7, 18.9)]
    words, seam = join(left, right, 18.0, T)
    assert "آرام" in [w.text for w in words]
    assert seam.doubtful


def test_only_two_letters_change():
    assert fix_letters("علي كتاب") == "علی کتاب"
    same = "مسؤول، رأی، خانۀ، مدرسة، می‌گه می‌گه ۱۲"
    assert fix_letters(same) == same


def test_loud_but_unwritten_is_marked():
    levels = np.full(3000, -70.0)
    levels[500:1000] = -20
    levels[2000:2200] = -20
    marks = checks.unwritten([Word("سلام", 10.0, 20.0)], levels, 60.0, T)
    assert [round(m.start) for m in marks] == [40]


def test_repeats_are_marked_not_removed():
    words = [Word(t, i, i + 0.5) for i, t in enumerate("خب خب خب این مهم است این مهم است این مهم است تمام".split())]
    marks = checks.repeats(words)
    assert [(m.start, m.end) for m in marks] == [(3, 11.5)]


def test_her_corrections_are_never_overwritten(tmp_path):
    first, digest = output.write("متن\n".encode(), tmp_path, "درس")
    again, _ = output.write("متن تازه\n".encode(), tmp_path, "درس", (str(first), digest))
    assert again == first
    first.write_text("اصلاح او", encoding="utf-8")
    other, _ = output.write("متن سوم\n".encode(), tmp_path, "درس", (str(first), digest))
    assert other != first and first.read_text(encoding="utf-8") == "اصلاح او"


def test_two_recordings_with_the_same_name(tmp_path):
    for n, folder in enumerate("ab"):
        (tmp_path / folder).mkdir()
        make(tmp_path / folder / "درس ۱.wav", 5, seed=n)
        worker, _ = write(tmp_path, tmp_path / folder / "درس ۱.wav")
    assert len(list((tmp_path / "texts").glob("*.txt"))) == 2


def test_the_same_recording_is_recognised(tmp_path):
    make(tmp_path / "a.wav", 5)
    worker, id = write(tmp_path, tmp_path / "a.wav")
    (tmp_path / "a.wav").rename(tmp_path / "b.wav")
    assert worker.store.add(tmp_path / "b.wav", 5) == (id, False)


def test_broken_files_fail_clearly(tmp_path):
    (tmp_path / "bad.mp3").write_bytes(b"not sound" * 100)
    with pytest.raises(audio.AudioError) as error:
        audio.probe(tmp_path / "bad.mp3")
    assert error.value.kind == "broken"


def test_settings_that_overflow_the_model_are_refused():
    with pytest.raises(ValueError):
        Tuning(core_max=19)


def test_a_recording_that_changes_format_midway(tmp_path):
    """Two mp3 files glued together, as some phone recorders do after a phone call."""
    import av

    glued = b""
    for rate, layout, seconds in ((44_100, "stereo", 4), (22_050, "mono", 6)):
        part = tmp_path / f"{rate}.mp3"
        with av.open(str(part), "w") as out:
            stream = out.add_stream("libmp3lame", rate=rate, layout=layout)
            sound = (np.sin(np.arange(rate * seconds) / 20) * 8000).astype("<i2")
            channels = 2 if layout == "stereo" else 1
            frame = av.AudioFrame.from_ndarray(np.repeat(sound, channels).reshape(1, -1), format="s16", layout=layout)
            frame.sample_rate = rate
            out.mux(stream.encode(frame))
            out.mux(stream.encode(None))
        glued += part.read_bytes()
    (tmp_path / "glued.mp3").write_bytes(glued)
    audio.decode(tmp_path / "glued.mp3", tmp_path / "glued.pcm")
    assert audio.length(tmp_path / "glued.pcm") == pytest.approx(10, abs=0.3)
    audio.shrink(tmp_path / "glued.mp3", tmp_path / "glued.ogg")
    assert audio.probe(tmp_path / "glued.ogg") == pytest.approx(10, abs=0.3)


def test_the_small_copy_is_complete_and_in_time(tmp_path):
    make(tmp_path / "lesson.wav", 120, seed=9)
    audio.shrink(tmp_path / "lesson.wav", tmp_path / "lesson.ogg")
    for name in ("lesson.wav", "lesson.ogg"):
        audio.decode(tmp_path / name, tmp_path / (name + ".pcm"))
    before, after = (audio.read(tmp_path / f"lesson.{kind}.pcm", 0, 130) for kind in ("wav", "ogg"))
    assert len(before) == len(after)
    for second in range(120):
        part = slice(second * audio.RATE, (second + 1) * audio.RATE)
        assert np.mean(after[part] ** 2) == pytest.approx(np.mean(before[part] ** 2), rel=0.3, abs=1e-4)
    assert np.corrcoef(before, after)[0, 1] > 0.95


def test_unwritten_sound_is_never_hidden_inside_another_mark():
    marks = [Mark(10, 10.5, "unsure"), Mark(10.5, 40, "unwritten"), Mark(40.1, 40.4, "unsure"), Mark(40.5, 41, "seam")]
    assert checks.tidy(marks) == [*marks[:2], Mark(40.1, 41, "unsure")]
    same = checks.tidy([Mark(0, 0.8, "damaged"), Mark(0, 5, "unwritten")])
    assert len({m.start for m in same}) == 2, "each can be ticked by itself"
    around = [Mark(1, 21, "unwritten"), Mark(21.2, 40, "unwritten")]
    assert checks.tidy(around) == around, "correcting the short word between them must not take them along"
