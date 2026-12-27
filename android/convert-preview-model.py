"""Makes the small model that shows words while someone talks, from the one that NVIDIA publishes:
https://huggingface.co/nvidia/stt_en_fastconformer_hybrid_medium_streaming_80ms_pc

    pip install torch==2.8.0 "nemo_toolkit[asr]==3.1.0" onnx==1.24.0 onnxruntime==1.32.0
    python convert-preview-model.py stt_en_fastconformer_hybrid_medium_streaming_80ms_pc.nemo folder

It keeps the transducer half, in the form that sherpa-onnx reads, with 8-bit weights. The build
doesn't run this: get-speech-engine.sh downloads the result."""

import sys
import tempfile
from pathlib import Path

import nemo.collections.asr as nemo_asr
import onnx
import torch
from onnxruntime.quantization import QuantType, quantize_dynamic


def last(value: int | list[int]) -> int:
    """NeMo lists the first step and all others where they differ."""
    return value[-1] if isinstance(value, list) else value


@torch.no_grad()
def main(source: Path, target: Path) -> None:
    model = nemo_asr.models.ASRModel.restore_from(str(source), map_location="cpu")
    model.change_decoding_strategy(decoder_type="rnnt")
    model.set_export_config({"decoder_type": "rnnt", "cache_support": True})
    model.eval()
    encoder, decoder = model.encoder, model.decoder
    step = encoder.streaming_cfg
    facts = {
        "vocab_size": decoder.vocab_size,
        "window_size": last(step.chunk_size) + last(step.pre_encode_cache_size),
        "chunk_shift": last(step.chunk_size),
        "normalize_type": "",
        "cache_last_channel_dim1": len(encoder.layers),
        "cache_last_channel_dim2": step.last_channel_cache_size,
        "cache_last_channel_dim3": encoder.d_model,
        "cache_last_time_dim1": len(encoder.layers),
        "cache_last_time_dim2": encoder.d_model,
        "cache_last_time_dim3": encoder.conv_context_size[0],
        "pred_rnn_layers": decoder.pred_rnn_layers,
        "pred_hidden": decoder.pred_hidden,
        "subsampling_factor": 8,
        "model_type": "EncDecHybridRNNTCTCBPEModel",
        "version": "1",
        "model_author": "NVIDIA",
        "license": "CC BY 4.0, converted and made smaller",
        "url": "https://huggingface.co/nvidia/stt_en_fastconformer_hybrid_medium_streaming_80ms_pc",
    }
    target.mkdir(parents=True, exist_ok=True)
    pieces = [*model.joint.vocabulary, "<blk>"]
    (target / "tokens.txt").write_text("".join(f"{p} {n}\n" for n, p in enumerate(pieces)), "utf-8")
    with tempfile.TemporaryDirectory() as folder:
        for name, part in (("encoder", encoder), ("decoder", decoder), ("joiner", model.joint)):
            large = str(Path(folder) / f"{name}.onnx")
            part.export(large)
            graph = onnx.load(large)
            for node in graph.graph.node:
                node.doc_string = ""
            if name == "encoder":
                onnx.helper.set_model_props(graph, {k: str(v) for k, v in facts.items()})
            onnx.save(graph, large)
            quantize_dynamic(large, str(target / f"{name}.onnx"), weight_type=QuantType.QUInt8)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
