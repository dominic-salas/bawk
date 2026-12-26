"""Says a recording again and again at the microphone of a simulated phone.
Usage: speak.py RECORDING.wav PORT FOLDER, with the emulator's own description of its door in FOLDER."""

import sys
import time
import wave

import grpc

recording, port, folder = sys.argv[1:]
sys.path.insert(0, folder)
import emulator_controller_pb2 as said  # noqa: E402
import emulator_controller_pb2_grpc as door  # noqa: E402

PIECE = 0.02  # seconds
with wave.open(recording) as file:
    rate = file.getframerate()
    sound = file.readframes(file.getnframes()) + bytes(3 * rate)  # and 1.5 s of quiet
size = int(rate * PIECE) * 2
form = said.AudioFormat(samplingRate=rate, channels=said.AudioFormat.Mono, format=said.AudioFormat.AUD_FMT_S16)


def pieces():
    at, due = 0, time.monotonic()
    while True:
        yield said.AudioPacket(format=form, audio=sound[at : at + size])
        at = at + size if at + size < len(sound) else 0
        due += PIECE
        time.sleep(max(0, due - time.monotonic()))


phone = door.EmulatorControllerStub(grpc.insecure_channel(f"localhost:{port}"))
last = ""
while True:
    try:
        phone.injectAudio(pieces())
        now = "The phone stopped listening."
    except grpc.RpcError as error:
        now = f"{error.code()} {error.details()}"
    if now != last:
        print(time.strftime("%H:%M:%S"), now, flush=True)
        last = now
    time.sleep(1)
