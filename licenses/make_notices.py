"""Puts the licences of everything that is inside Bawk into one text, which the app shows.

    python make_notices.py android ../android/app/src/main/res/raw/notices.txt
    python make_notices.py windows ../windows/bawk/data/notices.txt

The one for Windows has to run in the environment that the program is built from: the licences of
the Python packages come from there."""

import importlib.metadata
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
BOTH = [
    ("Parakeet Unified EN 0.6B, the speech model", "parakeet.txt"),
    ("ONNX Runtime", "onnxruntime.txt"),
    ("Eigen (https://gitlab.com/libeigen/eigen)", "mpl-2.0.txt"),
    ("Doto, a font", "doto-OFL.txt"),
    ("Martian Mono, a font", "martianmono-OFL.txt"),
    ("Sofia Sans, a font", "sofiasans-OFL.txt"),
    ("Sofia Sans Condensed, a font", "sofiasanscondensed-OFL.txt"),
]
ONLY = {
    "android": [
        ("The speech model that shows words while you talk", "live-preview.txt"),
        ("sherpa-onnx, kaldi-native-fbank, kaldi-decoder and OpenFst", "sherpa-onnx.txt"),
        (
            "AndroidX, Jetpack Compose, Kotlin, kotlinx.coroutines, OkHttp and Okio,"
            " under the Apache License 2.0",
            "sherpa-onnx.txt",
        ),
        ("Public Suffix List (https://publicsuffix.org), inside OkHttp", "mpl-2.0.txt"),
        ("Apache Commons Compress, under the Apache License 2.0", "commons-compress-NOTICE.txt"),
    ],
    "windows": [
        ("The list of everyday words", "scowl.txt"),
        ("PortAudio", "portaudio.txt"),
        ("Python.NET", "pythonnet.txt"),
        ("clr-loader", "clr-loader.txt"),
    ],
}
_BUILDING = {"altgraph", "pefile", "pip", "pyinstaller", "pyinstaller-hooks-contrib", "setuptools"}
_TESTING = set(
    "ast-serialize colorama iniconfig librt mypy mypy-extensions packaging pathspec pluggy pygments"
    " pytest pywin32-ctypes ruff".split()
)


def packages() -> list[tuple[str, str]]:
    """The Python packages that end up in the program, each with its licence."""
    found = {}
    for package in importlib.metadata.distributions():
        name = re.sub(r"[-_.]+", "-", package.name).lower()
        if name in _BUILDING | _TESTING:
            continue
        files = [f for f in package.files or [] if re.search(r"licen[sc]e|copying|notice", f.name, re.I)]
        texts = [f.locate().read_text("utf-8", "replace") for f in files if f.suffix != ".py"]
        kind = package.metadata.get("License-Expression") or package.metadata.get("License") or ""
        found[name] = (package.name, "\n\n".join(texts) or f"Under this licence: {kind}")
    python = next(
        (p for p in (Path(sys.base_prefix) / n for n in ("LICENSE.txt", "LICENSE")) if p.is_file()),
        None,
    )
    return [
        *(found[name] for name in sorted(found)),
        ("Python", python.read_text("utf-8") if python else "https://docs.python.org/3/license.html"),
    ]


def main(kind: str, target: Path) -> None:
    parts = [(title, (HERE / file).read_text("utf-8")) for title, file in BOTH + ONLY[kind]]
    if kind == "windows":
        parts += packages()
    known: dict[str, str] = {}
    lines = ["Bawk is made with the work of others. Thank you to all of them."]
    for title, text in parts:
        text = "\n".join(line.rstrip() for line in text.strip().splitlines())
        again = known.setdefault(text, title)
        lines += ["", "", title, "=" * len(title), "", text if again == title else f"The same text as for: {again}"]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", "utf-8")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
