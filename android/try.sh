#!/usr/bin/env bash
# Tries the finished app on a simulated phone, with the real speech model and a voice at its microphone.
# Usage: ./try.sh [Android API level]. Needs Linux with KVM, the Android SDK and Python.
set -euo pipefail
cd "$(dirname "$0")"
api=${1:-36}
sdk=${ANDROID_HOME:?The Android SDK is needed}
out=$PWD/build/try
image="system-images;android-$api;google_apis;x86_64"
model=https://github.com/dominic-salas/bawk/releases/download/speech-model-1/sherpa-onnx-nemo-parakeet-unified-en-0.6b-int8-non-streaming.tar.bz2
work=$(mktemp -d)
jobs=()
finish() {
  for job in "${jobs[@]}"; do kill "$job" 2>/dev/null || true; done
  rm -rf "$work"
}
trap finish EXIT
rm -rf "$out" && mkdir -p "$out"

# A throwaway key, only so that the simulated phone accepts the app.
export BAWK_KEYSTORE=$work/key.p12 BAWK_KEYSTORE_PASSWORD=tryout
keytool -genkeypair -keystore "$BAWK_KEYSTORE" -storetype PKCS12 -storepass tryout -alias bawk \
  -keyalg RSA -keysize 2048 -validity 2 -dname CN=tryout
./gradlew -Pabi=x86_64 :app:assembleRelease :tryout:assembleDebug

# The example recording that comes with the model, again and again, at the phone's microphone.
curl -fsSL --retry 3 "$model" | tar -xjO --wildcards '*/test_wavs/0.wav' > "$work/voice.wav"

tools=$sdk/cmdline-tools/latest/bin
(yes || true) | "$tools/sdkmanager" --install "$image" emulator platform-tools > /dev/null
export ANDROID_AVD_HOME=$work/avd
mkdir -p "$ANDROID_AVD_HOME"
echo no | "$tools/avdmanager" create avd --name tryout --package "$image" --device pixel_6
"$sdk/emulator/emulator" -avd tryout -no-window -no-snapshot -no-boot-anim -gpu swiftshader_indirect \
  -memory 6144 -cores 4 -partition-size 8192 -grpc 8554 > "$out/emulator.txt" 2>&1 &
jobs+=($!)
adb=$sdk/platform-tools/adb
timeout 600 "$adb" wait-for-device shell 'while [ "$(getprop sys.boot_completed)" != 1 ]; do sleep 2; done'
"$adb" shell settings put system screen_off_timeout 1800000
"$adb" shell wm dismiss-keyguard
"$adb" shell mkdir -p /data/local/tmp/bawk

python3 -m venv "$work/python"
"$work/python/bin/pip" install -q grpcio grpcio-tools
"$work/python/bin/python" -m grpc_tools.protoc -I "$sdk/emulator/lib" \
  --python_out="$work" --grpc_python_out="$work" emulator_controller.proto
"$work/python/bin/python" tryout/speak.py "$work/voice.wav" 8554 "$work" > "$out/voice.txt" 2>&1 &
jobs+=($!)

"$adb" install -r app/build/outputs/apk/release/app-release.apk
"$adb" install -r tryout/build/outputs/apk/debug/tryout-debug.apk
"$adb" logcat -c
result=$("$adb" shell am instrument -w app.bawk.tryout/androidx.test.runner.AndroidJUnitRunner | tee /dev/stderr)
"$adb" logcat -d > "$out/log.txt"
grep -E "BawkTryout|AndroidRuntime|FATAL" "$out/log.txt" | tail -60 || true
"$adb" pull /data/local/tmp/bawk "$out/pictures" || true
for file in voice emulator; do echo "$file:"; tail -n 20 "$out/$file.txt"; done
grep -q "^OK (" <<< "$result"
