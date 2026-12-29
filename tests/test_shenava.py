"""The real sherpa-onnx library with a handmade model, so that we know our side of the connection works.

The model writes one word for each loud stretch. It says nothing about the accuracy of the real one.
"""

import hashlib

import numpy as np
import pytest

from roonevis.audio import RATE
from roonevis.engines import EngineError, make
from roonevis.engines.package import Package
from roonevis.engines.models import MODELS as ALL
from roonevis.engines.shenava import MODELS, Shenava, words_from_tokens
from roonevis.tuning import Tuning


def test_words_from_tokens():
    words = words_from_tokens(["▁می", "\u200cگه", "▁سلام", "."], [0.08, 0.24, 1.0, 1.2], 10.0)
    assert [w.text for w in words] == ["می\u200cگه", "سلام."]
    assert words[0].start == pytest.approx(10.08) and words[1].end == pytest.approx(11.28)


def test_missing_model_is_explained(tmp_path):
    with pytest.raises(EngineError) as error:
        Shenava(tmp_path, 1)
    assert error.value.kind == "no_model"


def save(graph, path, **facts):
    import onnx
    from onnx import helper as h

    model = h.make_model(graph, opset_imports=[h.make_opsetid("", 13)], ir_version=8)
    for key, value in facts.items():
        entry = model.metadata_props.add()
        entry.key, entry.value = key, value
    path.parent.mkdir(parents=True, exist_ok=True)
    onnx.save(model, path)


def tiny_ctc(folder):
    pytest.importorskip("onnx")
    from onnx import TensorProto as P
    from onnx import helper as h

    nodes = [
        h.make_node("ReduceMean", ["audio_signal"], ["mean"], axes=[1], keepdims=1),
        h.make_node("AveragePool", ["mean"], ["pooled"], kernel_shape=[8], strides=[8], ceil_mode=1),
        h.make_node("Transpose", ["pooled"], ["steps"], perm=[0, 2, 1]),
        h.make_node("MatMul", ["steps", "weights"], ["scaled"]),
        h.make_node("Add", ["scaled", "bias"], ["scores"]),
        h.make_node("LogSoftmax", ["scores"], ["logprobs"], axis=-1),
    ]
    graph = h.make_graph(nodes, "tiny",
        [h.make_tensor_value_info("audio_signal", P.FLOAT, ["n", 80, "t"]), h.make_tensor_value_info("length", P.INT64, ["n"])],
        [h.make_tensor_value_info("logprobs", P.FLOAT, ["n", "s", 3])],
        [h.make_tensor("weights", P.FLOAT, [1, 3], [0, 1, 0]), h.make_tensor("bias", P.FLOAT, [3], [-50, 9, 0])])
    save(graph, folder / "model.onnx", vocab_size="3", subsampling_factor="8", normalize_type="",
         model_type="EncDecCTCModelBPE")
    (folder / "tokens.txt").write_text("<unk> 0\n▁سلام 1\n<blk> 2\n", encoding="utf-8")


def tiny_transducer(folder):
    """The encoder counts the loud stretches that have begun. The decoder's state counts the words written so far.
    The joiner writes a word while there are fewer words than stretches."""
    pytest.importorskip("onnx")
    from onnx import TensorProto as P
    from onnx import helper as h

    def info(name, kind, shape):
        return h.make_tensor_value_info(name, kind, shape)

    def number(name, value, kind=P.FLOAT):
        return h.make_tensor(name, kind, [len(value)] if isinstance(value, list) else [], value if isinstance(value, list) else [value])

    encoder = h.make_graph([
        h.make_node("ReduceMean", ["audio_signal"], ["mean"], axes=[1], keepdims=1),
        h.make_node("AveragePool", ["mean"], ["pooled"], kernel_shape=[8], strides=[8], ceil_mode=1),
        h.make_node("Greater", ["pooled", "quiet"], ["is_loud"]),
        h.make_node("Cast", ["is_loud"], ["loud"], to=P.FLOAT),
        h.make_node("Pad", ["loud", "one_before"], ["longer"]),
        h.make_node("Slice", ["longer", "zero", "last", "axis"], ["previous"]),
        h.make_node("Sub", ["loud", "previous"], ["change"]),
        h.make_node("Relu", ["change"], ["begins"]),
        h.make_node("CumSum", ["begins", "time"], ["outputs"]),
        h.make_node("Shape", ["outputs"], ["shape"]),
        h.make_node("Gather", ["shape", "axis"], ["encoded_lengths"]),
    ], "encoder", [info("audio_signal", P.FLOAT, ["n", 80, "t"]), info("length", P.INT64, ["n"])],
        [info("outputs", P.FLOAT, ["n", 1, "s"]), info("encoded_lengths", P.INT64, ["n"])],
        [number("quiet", -9.0), number("one_before", [0, 0, 1, 0, 0, 0], P.INT64), number("zero", [0], P.INT64),
         number("last", [-1], P.INT64), number("axis", [2], P.INT64), number("time", 2, P.INT64)])
    decoder = h.make_graph([
        h.make_node("Add", ["state", "one"], ["next_state"]),  # it also runs once before the first word
        h.make_node("Identity", ["next_state"], ["outputs"]),
        h.make_node("Identity", ["other"], ["next_other"]),
        h.make_node("Identity", ["target_length"], ["prednet_lengths"]),
        h.make_node("Shape", ["targets"], ["unused"]),
    ], "decoder", [info("targets", P.INT32, ["n", "u"]), info("target_length", P.INT32, ["n"]),
                   info("state", P.FLOAT, [1, "n", 1]), info("other", P.FLOAT, [1, "n", 1])],
        [info("outputs", P.FLOAT, ["n", 1, 1]), info("prednet_lengths", P.INT32, ["n"]),
         info("next_state", P.FLOAT, [1, "n", 1]), info("next_other", P.FLOAT, [1, "n", 1])], [number("one", 1.0)])
    joiner = h.make_graph([
        h.make_node("Sub", ["encoder_outputs", "decoder_outputs"], ["ahead"]),
        h.make_node("Unsqueeze", ["ahead", "axis"], ["wide"]),
        h.make_node("Mul", ["wide", "weights"], ["scaled"]),
        h.make_node("Add", ["scaled", "bias"], ["outputs"]),
    ], "joiner", [info("encoder_outputs", P.FLOAT, ["n", 1, 1]), info("decoder_outputs", P.FLOAT, ["n", 1, 1])],
        [info("outputs", P.FLOAT, ["n", 1, 1, 3])],
        [number("axis", [3], P.INT64), number("weights", [0.0, 1.0, 0.0]), number("bias", [-50.0, 0.5, 0.0])])
    save(encoder, folder / "encoder.int8.onnx", vocab_size="2", subsampling_factor="8", normalize_type="",
         pred_rnn_layers="1", pred_hidden="1", model_type="EncDecRNNTBPEModel")
    save(decoder, folder / "decoder.int8.onnx")
    save(joiner, folder / "joiner.int8.onnx")
    (folder / "tokens.txt").write_text("<unk> 0\n▁سلام 1\n<blk> 2\n", encoding="utf-8")


@pytest.mark.parametrize("name, tiny", [("shenava-transducer", tiny_transducer), ("shenava", tiny_ctc)])
def test_real_library(tmp_path, monkeypatch, name, tiny):
    folder = tmp_path / "پوشهٔ مدل" / "models" / name
    tiny(folder)
    monkeypatch.setitem(MODELS, name, Package("", "", {p.name: (p.stat().st_size, "") for p in folder.iterdir()}))
    engine = make("local", tmp_path / "پوشهٔ مدل", Tuning(local_model=name, threads=1))
    sound = np.random.default_rng(0).normal(0, 1e-5, 6 * RATE).astype(np.float32)
    for a in (1.0, 3.0, 4.5):
        sound[round(a * RATE) : round((a + 0.6) * RATE)] += np.random.default_rng(1).normal(0, 0.3, round(0.6 * RATE))
    words = engine.hear(sound, 100.0)
    assert [w.text for w in words] == ["سلام"] * 3
    assert [w.start - 100 for w in words] == pytest.approx([1.0, 3.0, 4.5], abs=0.17)
    assert engine.hear(np.zeros(3200, np.float32), 0.0) == []


def test_the_app_uses_the_transducer_and_others_are_optional():
    assert Tuning().local_model == "shenava-transducer"
    assert all(len(checksum) == 64 for p in ALL.values() for _, checksum in p.files.values())
    assert all("/resolve/main/" not in p.source for p in ALL.values()), "a fixed version, not the newest one"


@pytest.fixture
def small(tmp_path):
    """A package on this computer."""
    (tmp_path / "service").mkdir()
    files = {"a.txt": b"one", "b.onnx": b"two" * 1000}
    for name, content in files.items():
        (tmp_path / "service" / name).write_bytes(content)
    return Package("", (tmp_path / "service").as_uri() + "/",
                   {n: (len(c), hashlib.sha256(c).hexdigest()) for n, c in files.items()})


def test_a_package_arrives_whole(small, tmp_path):
    parts = []
    small.download(tmp_path / "here", parts.append)
    assert small.installed(tmp_path / "here") and parts == sorted(parts) and parts[-1] == 1
    assert (tmp_path / "here" / "b.onnx").read_bytes() == b"two" * 1000


def test_a_damaged_file_is_fetched_again(small, tmp_path):
    small.download(tmp_path / "here")
    (tmp_path / "here" / "b.onnx").write_bytes(b"")  # a power cut can leave this
    assert not small.installed(tmp_path / "here")
    small.download(tmp_path / "here")
    assert small.installed(tmp_path / "here")


@pytest.mark.parametrize("wrong", [b"two" * 999, b"twx" * 1000])
def test_a_broken_or_changed_file_is_refused(small, tmp_path, wrong):
    (tmp_path / "service" / "b.onnx").write_bytes(wrong)
    with pytest.raises(OSError):
        small.download(tmp_path / "here")
    assert not small.installed(tmp_path / "here")
    assert [p.name for p in (tmp_path / "here").iterdir()] == ["a.txt"]
