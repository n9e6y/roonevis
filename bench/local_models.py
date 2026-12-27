"""Hear one recording with several local models, on the same pieces, and write the texts side by side.

    models/bench/.venv/bin/python bench/local_models.py bench/audio/lesson.mp3 shenava nano nava

Needs its own environment with sherpa-onnx, pywhispercpp, numpy and av. The app does not use pywhispercpp.
Results go to bench/hyps/, which git ignores. This is a first look, not the bake-off: there is no reference text.
Pieces have no shared seconds here, because Whisper models give no dependable word times. So a word at a cut can
suffer, for every model alike.
"""

import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from roonevis import audio, cutting  # noqa: E402
from roonevis.tuning import Tuning  # noqa: E402

THREADS = 4  # what the app uses at most
BENCH = ROOT / "models" / "bench"
SHENAVA = Path(os.environ.get("SHENAVA", ROOT / "models" / "home" / "models" / "shenava"))


def shenava():
    from roonevis.engines.shenava import Shenava

    engine = Shenava(SHENAVA, THREADS)
    return lambda sound: " ".join(w.text for w in engine.hear(sound, 0.0))


def nano():
    """Nava Nano: a small streaming model. We feed it a whole piece at once."""
    import sherpa_onnx

    folder = BENCH / "nano"
    engine = sherpa_onnx.OnlineRecognizer.from_transducer(
        tokens=str(folder / "tokens.txt"), encoder=str(folder / "encoder.int8.onnx"),
        decoder=str(folder / "decoder.int8.onnx"), joiner=str(folder / "joiner.int8.onnx"),
        num_threads=THREADS, decoding_method="modified_beam_search", max_active_paths=4)

    def hear(sound):
        stream = engine.create_stream()
        stream.accept_waveform(audio.RATE, sound)
        stream.accept_waveform(audio.RATE, np.zeros(audio.RATE // 2, np.float32))
        stream.input_finished()
        while engine.is_ready(stream):
            engine.decode_stream(stream)
        return engine.get_result(stream).strip()

    return hear


def transducer(words: Path | None = None):
    """Shenava's other decoder, which can be given a list of subject words, one phrase on each line."""
    import sherpa_onnx

    folder = BENCH / "shenava-words"
    more = dict(decoding_method="modified_beam_search", max_active_paths=4, hotwords_file=str(words), hotwords_score=2.0,
                modeling_unit="bpe", bpe_vocab=str(folder / "bpe.vocab")) if words else {}
    engine = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=str(folder / "encoder.int8.onnx"), decoder=str(folder / "decoder.int8.onnx"),
        joiner=str(folder / "joiner.int8.onnx"), tokens=str(folder / "tokens.txt"), model_type="nemo_transducer",
        num_threads=THREADS, **more)

    def hear(sound):
        stream = engine.create_stream()
        stream.accept_waveform(audio.RATE, sound)
        engine.decode_stream(stream)
        return stream.result.text.strip()

    return hear


def nava(gpu: bool = True):
    """Nava: Whisper Turbo trained on Persian, 5-bit. The graphics chip gives the same text, only sooner."""
    from pywhispercpp.model import ContextParams, Model

    engine = Model(str(BENCH / "nava" / "ggml-nava-q5_0.bin"), redirect_whispercpp_logs_to=None,
                   context_params=ContextParams(use_gpu=gpu))

    def hear(sound):
        parts = engine.transcribe(sound, language="fa", n_threads=THREADS, no_context=True, no_timestamps=True,
                                  print_progress=False, print_realtime=False)
        return " ".join(p.text.strip() for p in parts).strip()

    return hear


ENGINES = {"shenava": shenava, "shenava2": transducer, "shenava2-words": lambda: transducer(ROOT / "bench" / "audio" / "words.txt"),
           "nano": nano, "nava": nava, "nava-cpu": lambda: nava(gpu=False)}


def main(source: Path, names: list[str]) -> None:
    with tempfile.TemporaryDirectory() as folder:
        pcm = Path(folder) / "sound.pcm"
        audio.decode(source, pcm)
        duration = audio.length(pcm)
        pieces = cutting.plan(audio.loudness(pcm), duration, Tuning())
        sounds = [audio.read(pcm, a, b) for a, b in pieces]
    heard = {}
    for name in names:
        hear = ENGINES[name]()
        hear(sounds[-1])  # the first run is slower
        began = time.monotonic()
        heard[name] = [hear(sound) for sound in sounds]
        took = time.monotonic() - began
        print(f"{name:9} {duration / took:6.1f} times real time, {sum(len(t.split()) for t in heard[name])} words")
        out = ROOT / "bench" / "hyps" / name / f"{source.stem} by piece.txt"  # the app writes <name>.txt
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(t for t in heard[name] if t) + "\n", encoding="utf-8")
    if len(names) < 2:
        return
    lines = []
    for n, (a, b) in enumerate(pieces):
        if any(heard[name][n] for name in names):
            lines.append(f"{int(a) // 60:02}:{int(a) % 60:02} - {int(b) // 60:02}:{int(b) % 60:02}")
            lines += [f"[{name}]\n{heard[name][n] or '—'}" for name in names] + [""]
    side = ROOT / "bench" / "hyps" / f"{source.stem} side by side.txt"
    side.write_text("\n".join(lines), encoding="utf-8")
    print(side)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), sys.argv[2:] or ["shenava", "nano", "nava"])
