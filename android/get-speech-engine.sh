#!/usr/bin/env bash
# Downloads what the app is built with: the sherpa-onnx library, and the small model that shows
# words while someone talks (made by convert-preview-model.py, see ../licenses/live-preview.txt).
set -euo pipefail
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# get ADDRESS CHECKSUM FILE
get() {
  curl -fL --retry 3 -o "$work/$3" "$1"
  if ! echo "$2  $work/$3" | sha256sum -c --status; then
    echo "$3 is not the file that was expected (wrong checksum). Nothing was changed." >&2
    exit 1
  fi
}

version=2.0.4
get "https://github.com/k2-fsa/sherpa-onnx/releases/download/v$version/sherpa-onnx-$version.aar" \
  1a0408dd0b315e20c2f7a340476c56e5581e923f44e0dc38e9f7750640905efc sherpa-onnx.aar
get https://github.com/dominic-salas/bawk/releases/download/preview-model-1/live-preview-en.tar.bz2 \
  3ec3f79f224dcc1aacf702f0635347cb5eae5a74260227dddb4c49197c124071 live-preview-en.tar.bz2
tar -xjf "$work/live-preview-en.tar.bz2" -C "$work"

assets=app/src/main/assets/preview
mkdir -p app/libs "$assets"
mv "$work/sherpa-onnx.aar" app/libs/
mv "$work"/live-preview-en/{encoder,decoder,joiner}.onnx "$work/live-preview-en/tokens.txt" "$assets/"
