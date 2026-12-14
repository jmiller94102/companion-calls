#!/usr/bin/env python3
"""Milestone 13: split JM's two-voice recording by speaker (plan 11.0.1).

First run, with no speaker_roles.json: ask Deepgram once, save its answer and write a draft
transcript with S0: and S1: lines for JM to correct. Second run, after JM's speaker_roles.json:
write the segments and cut the resident clips. --again calls Deepgram a second time."""
import argparse
import json
import os
import pathlib
import sys
import wave

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import httpx  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

from db import contract  # noqa: E402

GOLDEN = ROOT / "fixtures/golden"
AUDIO = GOLDEN / "raw/sample_call.wav"
ANSWER = GOLDEN / "sample_call.deepgram.json"
ROLES = GOLDEN / "speaker_roles.json"


def scrubbed(text):
    for name, value in os.environ.items():
        if name.endswith("_API_KEY") and value:
            text = text.replace(value, f"<{name}>")
    return text


def transcribe(path):
    """The key is read here, by name, and goes only into the request header."""
    load_dotenv(ROOT / ".env")
    try:
        reply = httpx.post(
            "https://api.deepgram.com/v1/listen",
            params={"model": "nova-3", "diarize": "true", "filler_words": "true",
                    "punctuate": "true"},
            headers={"Authorization": "Token " + os.environ["DEEPGRAM_API_KEY"],
                     "Content-Type": "audio/wav"},
            content=pathlib.Path(path).read_bytes(), timeout=300)
    except Exception as error:  # a client may echo the header: scrub before anything prints it
        raise RuntimeError(scrubbed(f"Deepgram: {type(error).__name__}: {error}")) from None
    if reply.status_code != 200:
        sys.exit(f"Deepgram status {reply.status_code}")
    return reply.json()


def turns(words):
    """One turn per run of one speaker: never overlapping, never under 0.2 s."""
    out = []
    for w in words:
        if out and out[-1]["speaker"] == w["speaker"]:
            out[-1]["end"] = max(out[-1]["end"], w["end"])
            out[-1]["words"].append(w.get("punctuated_word", w["word"]))
            continue
        start = max(w["start"], out[-1]["end"]) if out else w["start"]
        out.append({"speaker": w["speaker"], "start": start, "end": max(w["end"], start),
                    "words": [w.get("punctuated_word", w["word"])]})
    for i, turn in enumerate(out):
        room = out[i + 1]["start"] if i + 1 < len(out) else turn["end"] + 1
        turn["end"] = round(min(max(turn["end"], turn["start"] + 0.2), room), 3)
    return out


def cut(segments):
    """Each resident turn of 10 to 60 s becomes a clip, sample for sample."""
    folder, clips = GOLDEN / "resident", []
    with wave.open(str(AUDIO)) as source:
        rate = source.getframerate()
        for seg in segments:
            if seg["role"] != "resident" or not 10 <= seg["end"] - seg["start"] <= 60:
                continue
            name = f"sample_{len(clips) + 1:02d}.wav"
            first, last = int(round(seg["start"] * rate)), int(round(seg["end"] * rate))
            source.setpos(first)
            with wave.open(str(folder / name), "wb") as out:
                out.setnchannels(source.getnchannels())
                out.setsampwidth(source.getsampwidth())
                out.setframerate(rate)
                out.writeframes(source.readframes(last - first))
            clips.append({"file": name, "start": seg["start"], "end": seg["end"]})
    (folder / "clips.json").write_text(json.dumps(clips, indent=1) + "\n")
    return clips


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--again", action="store_true")
    again = args.parse_args().again
    contract.assert_data_mode()
    if again or not ANSWER.exists():
        ANSWER.write_text(json.dumps(transcribe(AUDIO), indent=1) + "\n")
    words = json.loads(ANSWER.read_text())["results"]["channels"][0]["alternatives"][0]["words"]
    found = turns(words)
    if not ROLES.exists():
        draft = GOLDEN / "sample_call.txt"
        if draft.exists():
            sys.exit(f"{draft.name} is already there; it may hold corrections, so it is kept")
        draft.write_text("".join(f"S{t['speaker']}: {' '.join(t['words'])}\n" for t in found))
        print(f"draft: {len(found)} turns in {draft.relative_to(ROOT)}. Next: speaker_roles.json")
        return
    roles = json.loads(ROLES.read_text())
    segments = [{"start": t["start"], "end": t["end"], "role": roles[str(t["speaker"])]}
                for t in found]
    (GOLDEN / "sample_call.speakers.json").write_text(json.dumps(segments, indent=1) + "\n")
    print(f"{len(segments)} segments, {len(cut(segments))} resident clips")


if __name__ == "__main__":
    main()
