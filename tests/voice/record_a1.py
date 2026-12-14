"""Records Deepgram's replies for A1's golden clips. Run once: .venv/bin/python -m tests.voice.record_a1

Spends Deepgram credit. Saves tests/voice/recorded/a1_<clip>.json, which test A1 replays."""
import hashlib
import json
import os
import pathlib

import httpx
from dotenv import load_dotenv

from db.contract import assert_data_mode

ROOT = pathlib.Path(__file__).resolve().parents[2]
URL = "https://api.deepgram.com/v1/listen"
PARAMS = {"model": "nova-3", "language": "en", "filler_words": "true", "punctuate": "true"}


def scrubbed(err):
    text = str(err)
    for name, value in os.environ.items():
        if name.endswith("_API_KEY") and value.strip():
            text = text.replace(value.strip(), "***")
    return text[:300]


def main():
    load_dotenv(ROOT / ".env")
    assert_data_mode()
    out = ROOT / "tests/voice/recorded"
    out.mkdir(exist_ok=True)
    script = json.loads((ROOT / "fixtures/golden/scripts/fallback.json").read_text())
    for clip in script["clips"]:
        audio = (ROOT / "fixtures/golden" / clip["file"]).read_bytes()
        failure = None
        try:
            r = httpx.post(URL, params=PARAMS, content=audio, timeout=30,
                           headers={"Authorization": f"Token {os.environ['DEEPGRAM_API_KEY'].strip()}",
                                    "Content-Type": "audio/wav"})
            r.raise_for_status()
        except Exception as e:  # re-raised below without the key
            failure = scrubbed(e)
        if failure:
            raise SystemExit(f"Deepgram: {failure}")
        name = f"a1_{pathlib.Path(clip['file']).stem}.json"
        (out / name).write_text(json.dumps(
            {"clip": clip["file"], "params": PARAMS, "audio_sha256": hashlib.sha256(audio).hexdigest(),
             "response": r.json()}, indent=1) + "\n")
        print(f"recorded {name}")


if __name__ == "__main__":
    main()
