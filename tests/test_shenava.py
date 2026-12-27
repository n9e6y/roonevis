"""The real sherpa-onnx library with a handmade model, so that we know our side of the connection works.

The model writes one word for each loud stretch. It says nothing about the accuracy of the real one.
"""

import numpy as np
import pytest

from roonevis.audio import RATE
from roonevis.engines import EngineError
from roonevis.engines.shenava import Shenava, words_from_tokens


def test_words_from_tokens():
    words = words_from_tokens(["▁می", "\u200cگه", "▁سلام", "."], [0.08, 0.24, 1.0, 1.2], 10.0)
    assert [w.text for w in words] == ["می\u200cگه", "سلام."]
    assert words[0].start == pytest.approx(10.08) and words[1].end == pytest.approx(11.28)


def test_missing_model_is_explained(tmp_path):
    with pytest.raises(EngineError) as error:
        Shenava(tmp_path, 1)
    assert error.value.kind == "no_model"


def tiny_model(folder):
    onnx = pytest.importorskip("onnx")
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
    model = h.make_model(graph, opset_imports=[h.make_opsetid("", 13)], ir_version=8)
    for key, value in {"vocab_size": "3", "subsampling_factor": "8", "normalize_type": "",
                       "model_type": "EncDecCTCModelBPE"}.items():
        entry = model.metadata_props.add()
        entry.key, entry.value = key, value
    folder.mkdir(parents=True)
    onnx.save(model, folder / "model.onnx")
    (folder / "tokens.txt").write_text("<unk> 0\n▁سلام 1\n<blk> 2\n", encoding="utf-8")


def test_real_library(tmp_path):
    folder = tmp_path / "پوشهٔ مدل"
    tiny_model(folder)
    sound = np.random.default_rng(0).normal(0, 1e-5, 6 * RATE).astype(np.float32)
    for a in (1.0, 3.0, 4.5):
        sound[round(a * RATE) : round((a + 0.6) * RATE)] += np.random.default_rng(1).normal(0, 0.3, round(0.6 * RATE))
    words = Shenava(folder, 1).hear(sound, 100.0)
    assert [w.text for w in words] == ["سلام"] * 3
    assert [w.start - 100 for w in words] == pytest.approx([1.0, 3.0, 4.5], abs=0.17)
    assert Shenava(folder, 1).hear(np.zeros(3200, np.float32), 0.0) == []
