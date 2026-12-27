"""Hear one recording with several local models, on the same pieces, and write the texts side by side.

    models/bench/.venv/bin/python bench/local_models.py bench/audio/lesson.mp3 shenava nano nava

Needs its own environment with sherpa-onnx, pywhispercpp, numpy and av. The app does not use pywhispercpp.
To see the results in a window, use bench/compare.py. It runs this script with --live, for one model at a time.

Results go to bench/hyps/, which git ignores. This is a first look, not the bake-off: there is no reference text.
Pieces have no shared seconds here, because Whisper models give no dependable word times. So a word at a cut can
suffer, for every model alike.
"""

import json
import os
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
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


@dataclass(frozen=True)
class Model:
    title: str
    note: str
    make: Callable
    files: tuple[Path, ...]  # what must be there before it can run

    def installed(self) -> bool:
        return all(f.exists() for f in self.files)


HYPS = ROOT / "bench" / "hyps"
WORDS = ROOT / "bench" / "audio" / "words.txt"
_TRANSDUCER = tuple(BENCH / "shenava-words" / f for f in ("encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt"))
_NANO = tuple(BENCH / "nano" / f for f in ("encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt"))
_NAVA = (BENCH / "nava" / "ggml-nava-q5_0.bin",)

MODELS = {
    "shenava": Model("Shenava", "CTC, in the app now", shenava, (SHENAVA / "model.onnx", SHENAVA / "tokens.txt")),
    "shenava2": Model("Shenava transducer", "suggested replacement", transducer, _TRANSDUCER),
    "shenava2-words": Model("Shenava transducer + words", "given a list of subject words", lambda: transducer(WORDS),
                            (*_TRANSDUCER, BENCH / "shenava-words" / "bpe.vocab", WORDS)),
    "nano": Model("Nava Nano", "small streaming model", nano, _NANO),
    "nava": Model("Nava", "Whisper Turbo, graphics chip", nava, _NAVA),
    "nava-cpu": Model("Nava, no graphics chip", "same model, for its speed", lambda: nava(gpu=False), _NAVA),
}


def fingerprint(source: Path) -> list[int]:
    """Tells whether a saved result belongs to the recording as it is now."""
    facts = source.stat()
    return [facts.st_size, facts.st_mtime_ns]


def result_file(name: str, source: Path) -> Path:
    return HYPS / name / f"{source.name}.json"


def prepare(source: Path) -> tuple[float, list[tuple[float, float]], list[np.ndarray]]:
    with tempfile.TemporaryDirectory() as folder:
        pcm = Path(folder) / "sound.pcm"
        audio.decode(source, pcm)
        duration = audio.length(pcm)
        pieces = cutting.plan(audio.loudness(pcm), duration, Tuning())
        return duration, pieces, [audio.read(pcm, a, b) for a, b in pieces]


def run(name: str, source: Path, prepared, tell: Callable[[dict], None] = lambda _: None) -> list[str]:
    """Hear every piece with one model. The result is saved only when all pieces are heard."""
    duration, pieces, sounds = prepared
    tell({"pieces": pieces})
    hear = MODELS[name].make()
    hear(sounds[-1])  # the first run is slower
    texts, took = [], 0.0
    for n, sound in enumerate(sounds):
        began = time.monotonic()
        texts.append(hear(sound))
        took += time.monotonic() - began
        tell({"n": n, "text": texts[-1]})
    out = result_file(name, source)
    out.parent.mkdir(parents=True, exist_ok=True)
    (out.parent / f"{source.stem} by piece.txt").write_text(  # the app writes <name>.txt
        "\n".join(t for t in texts if t) + "\n", encoding="utf-8")
    part = out.with_suffix(".part")
    part.write_text(json.dumps({"source": fingerprint(source), "pieces": pieces, "texts": texts, "speed": duration / took,
                                "ran": time.time()}, ensure_ascii=False), encoding="utf-8")
    os.replace(part, out)
    return texts


def main(source: Path, names: list[str]) -> None:
    prepared = prepare(source)
    pieces = prepared[1]
    heard = {}
    for name in names:
        heard[name] = run(name, source, prepared)
        speed = json.loads(result_file(name, source).read_text(encoding="utf-8"))["speed"]
        print(f"{name:9} {speed:6.1f} times real time, {sum(len(t.split()) for t in heard[name])} words")
    if len(names) < 2:
        return
    lines = []
    for n, (a, b) in enumerate(pieces):
        if any(heard[name][n] for name in names):
            lines.append(f"{int(a) // 60:02}:{int(a) % 60:02} - {int(b) // 60:02}:{int(b) % 60:02}")
            lines += [f"[{name}]\n{heard[name][n] or '—'}" for name in names] + [""]
    side = HYPS / f"{source.stem} side by side.txt"
    side.write_text("\n".join(lines), encoding="utf-8")
    print(side)


if __name__ == "__main__":
    if sys.argv[1] == "--live":  # for compare.py: one JSON object on each line, plain ASCII
        path = Path(sys.argv[2]).resolve()
        run(sys.argv[3], path, prepare(path), lambda news: print(json.dumps(news), flush=True))
    else:
        main(Path(sys.argv[1]).resolve(), sys.argv[2:] or ["shenava", "nano", "nava"])
