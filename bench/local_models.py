"""Hear one recording with several local models, on the same pieces, and write the texts side by side.

    models/bench/.venv/bin/python bench/local_models.py bench/audio/lesson.mp3 shenava2 nano nava
    uv run python bench/local_models.py --get          (which models there are)
    uv run python bench/local_models.py --get nava     (download one)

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
from roonevis import audio, cutting, system  # noqa: E402
from roonevis.engines.package import Package  # noqa: E402
from roonevis.engines import tinyasr  # noqa: E402
from roonevis.engines.shenava import MODELS as APP, Shenava  # noqa: E402
from roonevis.tuning import Tuning  # noqa: E402

THREADS = 4  # what the app uses at most
BENCH = ROOT / "models" / "bench"
# The app's data folder, or models/home in the project if it is there.
DATA = ROOT / "models" / "home" if (ROOT / "models" / "home").exists() and "ROONEVIS_HOME" not in os.environ else system.data_folder()
HOME = DATA / "models"


def shenava(name: str):
    """The app's own code."""
    engine = Shenava(HOME / name, THREADS, name)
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


def with_words(words: Path):
    """The transducer with a list of subject words, one phrase on each line. The app can't do this yet."""
    import sherpa_onnx

    folder = BENCH / "shenava-words"
    engine = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=str(folder / "encoder.int8.onnx"), decoder=str(folder / "decoder.int8.onnx"),
        joiner=str(folder / "joiner.int8.onnx"), tokens=str(folder / "tokens.txt"), model_type="nemo_transducer",
        num_threads=THREADS, decoding_method="modified_beam_search", max_active_paths=4, hotwords_file=str(words),
        hotwords_score=2.0, modeling_unit="bpe", bpe_vocab=str(folder / "bpe.vocab"))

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


def tiny():
    """The app's own code. The library must be there: native/tinyasr/build.py."""
    engine = tinyasr.TinyAsr(HOME / "tinyasr", THREADS)
    return lambda sound: " ".join(w.text for w in engine.hear(sound, 0.0))


@dataclass(frozen=True)
class Model:
    title: str
    note: str
    make: Callable
    folder: Path
    package: Package
    more: tuple[Path, ...] = ()  # what else must be there, and can't be downloaded

    def installed(self) -> bool:
        return self.package.installed(self.folder) and all(f.exists() for f in self.more)


HYPS = ROOT / "bench" / "hyps"
WORDS = ROOT / "bench" / "audio" / "words.txt"
_APP = APP["shenava-transducer"]
_WORDS = Package("", _APP.source, {**_APP.files, "bpe.vocab": (14919, "d45cf35573d8b92bda04a5eb53440ef49ec5e155cabb916b43edac3830c2c06e")})
_NANO = Package("", "https://huggingface.co/Nimruz/Nava-Nano-v1/resolve/ec74c9f56dedba177ec3e685ac945868b60c88d6/q8/", {
    "tokens.txt": (29118, "fb632348a1aea97e363b5d525b66edd6f712789fc232ab5b9c02b79514e48fb4"),
    "joiner.int8.onnx": (1058251, "f13b0cb908e8beddf161ec9f97279459a5856ca218c911e08c3b00e72f504705"),
    "decoder.int8.onnx": (1333331, "437b56fea3046342df20362a6dfb42cc0b252651c92615d203b03d67142168e8"),
    "encoder.int8.onnx": (70489381, "bd3109e2884bc24ede4c106a85bdc092c3e9fd9b1283190de17d50f81d1cb356")})
_NAVA = Package("", "https://huggingface.co/Nimruz/Nava-ggml/resolve/b4cc11c89fe8ec82619c8b4f97d1ea60c40ae6aa/", {
    "ggml-nava-q5_0.bin": (574041195, "e788c333480c50fbde2e4c7c145a46f90fed6e055892c9d81582a6d11af84b0f")})

MODELS = {
    "shenava2": Model("Shenava transducer", "in the app", lambda: shenava("shenava-transducer"), HOME / "shenava-transducer", _APP),
    "shenava": Model("Shenava CTC", "in the app before", lambda: shenava("shenava"), HOME / "shenava", APP["shenava"]),
    "shenava2-words": Model("Shenava transducer + words", "given a list of subject words", lambda: with_words(WORDS),
                            BENCH / "shenava-words", _WORDS, (WORDS,)),
    "tiny": Model("TinyASR", "in the app", tiny, HOME / "tinyasr", tinyasr.PACKAGE, (tinyasr.LIBRARY,)),
    "nano": Model("Nava Nano", "small streaming model", nano, BENCH / "nano", _NANO),
    "nava": Model("Nava", "Whisper Turbo, graphics chip", nava, BENCH / "nava", _NAVA),
    "nava-cpu": Model("Nava, no graphics chip", "same model, for its speed", lambda: nava(gpu=False), BENCH / "nava", _NAVA),
}


def get(names: list[str]) -> None:
    for name in names:
        model = MODELS[name]
        model.package.download(model.folder, lambda part: print(f"\r{name} {part:.0%}", end="", flush=True))
        print(f"\nready: {model.folder}")
    if not names:
        for name, model in MODELS.items():
            print(f"{name:15} {model.package.size / 1e6:4.0f} MB  {'downloaded' if model.installed() else '':11} {model.title}, {model.note}")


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
        began = time.perf_counter()  # on Windows, monotonic moves only every 16 ms
        texts.append(hear(sound))
        took += time.perf_counter() - began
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
    if sys.argv[1] == "--get":
        get(sys.argv[2:])
    elif sys.argv[1] == "--live":  # for compare.py: one JSON object on each line, plain ASCII
        path = Path(sys.argv[2]).resolve()
        run(sys.argv[3], path, prepare(path), lambda news: print(json.dumps(news), flush=True))
    else:
        main(Path(sys.argv[1]).resolve(), sys.argv[2:] or ["shenava2", "nano", "nava"])
