#!/usr/bin/env bash
# Downloads the sherpa-onnx Android library that the app is built with.
set -euo pipefail
cd "$(dirname "$0")"
version=2.0.4
sha=1a0408dd0b315e20c2f7a340476c56e5581e923f44e0dc38e9f7750640905efc
mkdir -p app/libs
curl -fL --retry 3 -o app/libs/sherpa-onnx.aar.part \
  "https://github.com/k2-fsa/sherpa-onnx/releases/download/v$version/sherpa-onnx-$version.aar"
echo "$sha  app/libs/sherpa-onnx.aar.part" | sha256sum -c --quiet
mv app/libs/sherpa-onnx.aar.part app/libs/sherpa-onnx.aar
