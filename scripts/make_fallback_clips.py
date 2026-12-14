#!/usr/bin/env python3
"""Speak fixtures/golden/scripts/fallback.json with Kokoro, one 16-bit wav per clip. No network."""
import array
import json
import pathlib
import wave

from kokoro_onnx import Kokoro

GOLDEN = pathlib.Path(__file__).resolve().parents[1] / "fixtures/golden"
MODELS = pathlib.Path.home() / ".cache/pipecat/kokoro-onnx"


def main():
    script = json.loads((GOLDEN / "scripts/fallback.json").read_text())
    kokoro = Kokoro(str(MODELS / "kokoro-v1.0.onnx"), str(MODELS / "voices-v1.0.bin"))
    for clip in script["clips"]:
        audio, rate = kokoro.create(clip["text"], voice=script["voice"], speed=script["speed"])
        samples = array.array("h", (int(max(-1.0, min(1.0, float(x))) * 32767) for x in audio))
        with wave.open(str(GOLDEN / clip["file"]), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(rate)
            out.writeframes(samples.tobytes())
        print(f"{clip['file']}: {len(samples) / rate:.1f} s")


if __name__ == "__main__":
    main()
