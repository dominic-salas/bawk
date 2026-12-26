"""The speech model in a program of its own, started by speech.py.

Reads recordings from standard input, each a length in bytes and then that many bytes of
32-bit samples, and answers each with one line of JSON. Ends when its input does."""

import json
import os
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

RATE = 16_000
THREADS = min(6, max(2, (os.cpu_count() or 4) // 2))  # more is no faster
NAME_BOOST = 2.0


def load(folder: Path, names: Path) -> Any:
    import sherpa_onnx

    options: dict[str, Any] = {}
    if names.is_file() and names.stat().st_size:
        # The model's pieces with a score each, which it needs to split the names.
        pieces = Path(tempfile.gettempdir()) / f"bawk-{os.getpid()}.vocab"
        lines = (folder / "tokens.txt").read_text(encoding="utf-8").splitlines()
        rows = (line.rsplit(" ", 1) for line in lines if " " in line)
        pieces.write_text("".join(f"{p}\t{-int(n)}\n" for p, n in rows), encoding="utf-8")
        options = {
            "decoding_method": "modified_beam_search",
            "hotwords_file": str(names),
            "hotwords_score": NAME_BOOST,
            "modeling_unit": "bpe",
            "bpe_vocab": str(pieces),
        }
    try:
        # On the processor: the graphics card may be busy with a game or a render.
        return sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(folder / "encoder.int8.onnx"),
            decoder=str(folder / "decoder.int8.onnx"),
            joiner=str(folder / "joiner.int8.onnx"),
            tokens=str(folder / "tokens.txt"),
            num_threads=THREADS,
            model_type="nemo_transducer",
            **options,
        )
    finally:
        if options:
            Path(options["bpe_vocab"]).unlink(missing_ok=True)


def main(folder: Path, names: Path) -> None:
    answers = os.fdopen(os.dup(1), "w", encoding="ascii")
    os.dup2(2, 1)  # whatever the library prints stays out of the answers
    model = load(folder, names)
    source = os.fdopen(0, "rb")  # sys.stdin is missing in a program without a console
    while size := int.from_bytes(source.read(4), "little"):
        samples = np.frombuffer(source.read(size), np.float32)
        stream = model.create_stream()
        stream.accept_waveform(RATE, samples)
        model.decode_stream(stream)
        answers.write(json.dumps(str(stream.result.text).strip()) + "\n")
        answers.flush()
