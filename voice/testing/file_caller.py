"""A caller that plays recorded clips (milestone A4, journey J1).

    python -m voice.testing.file_caller [--record]

Each resident clip of JM's acted recording is played through voice/pipeline.py respond() at real
speed, the companion answering, and saved as one call with its turns (data_source = the data
mode, fake here). Her turn's words and times come from the saved speech-to-text reply for the
recording (speech-to-text on her clip), through voice/testing/replay_call.py.

Without --record nothing leaves this Mac: what speech-to-text heard while the pipeline listened and
what the brain said are read from tests/voice/recorded/a4_run.json, and the brain is answered by a
small local server. --record is the one live run: it writes that file and spends a few Groq
requests (RECORD_LIMIT) and Deepgram streaming, using the keys the pipeline reads from the
environment."""
import argparse
import asyncio
import datetime as dt
import hashlib
import json
import os
import pathlib
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy
import soundfile
from pipecat.frames.frames import InputAudioRawFrame, TranscriptionFrame
from pipecat.processors.frame_processor import FrameProcessor

from db import contract
from voice import pipeline
from voice.testing import replay_call

GOLDEN = contract.ROOT / "fixtures/golden"
CLIP_DIR = GOLDEN / contract.Speaker.RESIDENT.value
CLIPS = json.loads((CLIP_DIR / "clips.json").read_text())[:4]  # sample_01 to sample_04
SAVED_REPLY = GOLDEN / "sample_call.deepgram.json"
RECORDING = contract.ROOT / "tests/voice/recorded/a4_run.json"
RATE = pipeline.SAMPLE_RATE
CHUNK = RATE // 50  # 20 ms
RECORD_LIMIT = 20  # Groq only, to protect its daily allowance; a Fireworks run has no limit (DECISIONS 2026-12-16)
REPLAY_STT, REPLAY_BRAIN = "A4_REPLAY_STT_VAR", "A4_REPLAY_BRAIN_VAR"  # names; values are fake


def sha256(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def clip_audio(clip):
    audio, rate = soundfile.read(CLIP_DIR / clip["file"], dtype="int16")
    assert rate == RATE and audio.ndim == 1, f"{clip['file']} is not 16 kHz mono"
    return audio


# ---- what speech-to-text hears while the pipeline listens ----

def replaying_ears(stream):
    """Stands in for Deepgram: each recorded transcript arrives once as much audio has come in."""

    class RecordedEars(FrameProcessor):
        Settings = pipeline.DeepgramSTTService.Settings

        def __init__(self, **kwargs):
            super().__init__()
            self._due = [(float(at), text) for at, text in stream]
            self._samples = 0

        async def process_frame(self, frame, direction):
            await super().process_frame(frame, direction)
            await self.push_frame(frame, direction)
            if isinstance(frame, InputAudioRawFrame):
                self._samples += len(frame.audio) // 2
                while self._due and self._due[0][0] <= self._samples / RATE:
                    _, text = self._due.pop(0)
                    await self.push_frame(TranscriptionFrame(text, "", "2026-01-01T00:00:00Z"))

    return RecordedEars


def recording_ears(stream):
    """The real Deepgram service, noting when (in seconds of her audio) each transcript arrives."""

    class RecordingEars(pipeline.Deepgram):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self._samples = 0

        async def process_frame(self, frame, direction):
            if isinstance(frame, InputAudioRawFrame):
                self._samples += len(frame.audio) // 2
            await super().process_frame(frame, direction)

        async def push_frame(self, frame, direction=pipeline.FrameDirection.DOWNSTREAM):
            if isinstance(frame, TranscriptionFrame):
                stream.append([round(self._samples / RATE, 3), frame.text])
            await super().push_frame(frame, direction)

    return RecordingEars


# ---- what the brain says ----

class RecordedBrain:
    """A local server that answers like Groq's chat endpoint with what was recorded.

    `said` maps what she said (the last message) to the reply. An unseen message gets the reply
    for the recorded one it shares most words at the start with, so a draft never fails."""

    def __init__(self, recorded_brain):
        self.requests = []
        self._said = {entry["user"]: entry["said"] for entry in recorded_brain}
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                heard = body["messages"][-1]["content"]
                fake.requests.append(heard)
                raw = json.dumps({
                    "id": "x", "object": "chat.completion", "created": 1, "model": "recorded",
                    "choices": [{"index": 0, "finish_reason": "stop",
                                 "message": {"role": "assistant", "content": fake.answer(heard)}}]}).encode()
                self.send_response(200)
                for name, value in {"content-type": "application/json",
                                    "content-length": str(len(raw))}.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(raw)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/openai/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def answer(self, heard):
        if heard in self._said:
            return self._said[heard]

        def shared(known):
            n = 0
            for a, b in zip(known.split(), heard.split()):
                if a != b:
                    break
                n += 1
            return n

        return self._said[max(self._said, key=shared)]

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


# ---- one clip, one call ----

def her_words(clip, heard_s):
    """The saved speech-to-text reply cut to this clip: times from the start of the clip."""
    saved = json.loads(SAVED_REPLY.read_text())["results"]["channels"][0]["alternatives"][0]["words"]
    words = []
    for w in saved:
        if clip["start"] <= w["start"] and w["end"] <= clip["start"] + heard_s + 0.2:
            words.append({**w, "start": round(w["start"] - clip["start"], 3),
                          "end": round(w["end"] - clip["start"], 3)})
    assert words, f"no saved words in {clip['file']}"
    text = " ".join(w.get("punctuated_word", w["word"]) for w in words)
    return {"results": {"channels": [{"alternatives": [{"transcript": text, "words": words}]}]}}


async def hear(clip, stt_key_name, brain_key_name, **respond_kwargs):
    """Plays one clip at real speed, then silence, until the companion has answered.
    Returns (reply, seconds of her audio played, seconds to her first audio, seconds of it).
    `respond_kwargs` go on to pipeline.respond (for example on_flag for the live guardrails)."""
    audio = clip_audio(clip)
    loop = asyncio.get_running_loop()
    began, played, spoke = [], [0], []

    async def microphone():
        began.append(loop.time())
        while True:
            await asyncio.sleep(max(began[0] + (played[0] + CHUNK) / RATE - loop.time(), 0))
            chunk = audio[played[0]:played[0] + CHUNK]
            played[0] += CHUNK
            yield numpy.pad(chunk, (0, CHUNK - len(chunk))).astype("int16").tobytes()

    async def speaker(pcm, sample_rate):
        spoke.append((loop.time() - began[0], len(pcm) / 2 / sample_rate))

    kwargs = {k: v for k, v in (("stt_key_name", stt_key_name), ("brain_key_name", brain_key_name)) if v}
    reply = await pipeline.respond(microphone(), speaker, **kwargs, **respond_kwargs)
    return (reply, min(played[0], len(audio)) / RATE, spoke[0][0] if spoke else 0.0,
            sum(s for _, s in spoke))


def save(conn, resident_id, clip, reply, heard_s, first_audio_s, spoken_s):
    """One call: her clip, then the companion's answer."""
    ended = round(heard_s, 3)
    starts = max(first_audio_s, ended)
    speakers = [{"start": 0.0, "end": ended, "role": contract.Speaker.RESIDENT.value},
                {"start": round(starts, 3), "end": round(starts + spoken_s, 3), "role": contract.Speaker.COMPANION.value}]
    with tempfile.TemporaryDirectory() as folder:
        speakers_file, reply_file = pathlib.Path(folder, "speakers.json"), pathlib.Path(folder, "reply.json")
        speakers_file.write_text(json.dumps(speakers))
        reply_file.write_text(json.dumps(her_words(clip, heard_s)))
        return replay_call.replay(
            conn, resident_id, wav=CLIP_DIR / clip["file"], speakers=speakers_file,
            reply=reply_file, said=reply.said.strip(), duration=round(starts + spoken_s))


def play_clips(conn, resident_id, clips=CLIPS, ears=None, stt_key_name=None, brain_key_name=None):
    """Every clip through respond(), one call saved for each. Returns the call ids.
    `ears(clip)` gives the speech-to-text stand-in or tap for a clip (None: the real Deepgram).
    The keys' names are for respond(); None leaves the pipeline's own."""
    call_ids, real_ears = [], pipeline.Deepgram
    for clip in clips:
        pipeline.Deepgram = ears(clip) if ears else real_ears
        try:
            reply, heard_s, first_audio_s, spoken_s = asyncio.run(hear(clip, stt_key_name, brain_key_name))
        except pipeline.BrainFailed as failed:
            # A brain that could not answer is no reply: nothing is saved for this clip.
            print(f"{clip['file']}: not saved, {failed}", flush=True)
            continue
        finally:
            pipeline.Deepgram = real_ears
        call_ids.append(save(conn, resident_id, clip, reply, heard_s, first_audio_s, spoken_s))
        print(f"{clip['file']}: call {call_ids[-1]}, said {reply.said!r}", flush=True)
    return call_ids


# ---- the recording ----

def load_recording(path=RECORDING):
    recording = json.loads(pathlib.Path(path).read_text())
    for clip, recorded in zip(CLIPS, recording["clips"], strict=True):
        assert recorded["file"] == clip["file"] and recorded["audio_sha256"] == sha256(
            CLIP_DIR / clip["file"]), f"{clip['file']} changed since it was recorded"
    return recording


def replay_ears(recording):
    """For play_clips: each clip hears what was recorded for it."""
    streams = {c["file"]: c["stream"] for c in recording["clips"]}
    return lambda clip: replaying_ears(streams[clip["file"]])


def record(conn, resident_id, path=RECORDING, limit=None):
    """The one live run. Plays the clips with the real services and writes the recording."""
    provider = os.environ.get("BRAIN_PROVIDER") or "groq"
    if limit is None and provider == "groq":
        limit = RECORD_LIMIT
    if provider not in ("groq", "fireworks"):
        raise SystemExit("BRAIN_PROVIDER must be unset or fireworks for the recording")
    # fireworks: the Nexus router (model `auto`), reasoning off, for this run only (DECISIONS
    # 2026-12-16). pipeline.py is not changed; the models the router picks are written down.
    routed, real_completion = set(), pipeline.litellm.acompletion
    if provider == "fireworks":
        async def completion(**kwargs):
            # "NONE".lower(): "none" is also an enum value in db/contract.py, which no product
            # file may type by hand (test_02_promises); this is Fireworks' reasoning setting.
            kwargs.update(model="openai/auto", reasoning_effort="NONE".lower())
            response = await real_completion(**kwargs)
            routed.add(response.model)
            return response

        pipeline.litellm.acompletion = completion
    clips, counted = [], [0]

    def ears(clip):
        clips.append({"file": clip["file"], "audio_sha256": sha256(CLIP_DIR / clip["file"]),
                      "stream": [], "brain": []})
        return recording_ears(clips[-1]["stream"])

    real_write = pipeline.Brain._write

    async def write(self, messages):
        if limit is not None and counted[0] >= limit:
            raise RuntimeError(f"stopped at {limit} brain requests")
        counted[0] += 1
        text = await real_write(self, messages)
        clips[-1]["brain"].append({"user": messages[-1]["content"], "said": text.strip()})
        return text

    pipeline.Brain._write = write
    try:
        saved = play_clips(conn, resident_id, ears=ears)
    finally:
        pipeline.Brain._write = real_write
        pipeline.litellm.acompletion = real_completion
    out = {"recorded": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
           "brain_model": "fireworks_ai/nexus-auto" if provider == "fireworks" else pipeline.BRAIN_MODEL,
           "routed_to": sorted(routed), "brain_requests": counted[0],
           "calls_saved": len(saved), "clips": clips}
    print(f"brain requests: {counted[0]}{'' if limit is None else f' of {limit}'}; clips saved: {len(saved)} of {len(CLIPS)}")
    if len(saved) == len(CLIPS):
        pathlib.Path(path).write_text(json.dumps(out, indent=1) + "\n")
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--record", action="store_true", help="the live run: writes the recording")
    parser.add_argument("--resident", help="resident id; in fake mode, the first seeded one")
    args = parser.parse_args(argv)
    contract.assert_data_mode()
    if args.resident is None and contract.data_mode() != contract.DataSource.FAKE:
        parser.error("--resident is needed outside fake mode")
    with contract.connect() as conn:
        resident = args.resident or conn.execute(
            "select id from residents where data_source = %s order by id limit 1",
            [contract.DataSource.FAKE]).fetchone()["id"]
        if args.record:
            from dotenv import load_dotenv
            load_dotenv(contract.ROOT / ".env")
            record(conn, resident)
            return
        os.environ[REPLAY_STT] = os.environ[REPLAY_BRAIN] = "not-a-key"
        recording = load_recording()
        brain = RecordedBrain([e for c in recording["clips"] for e in c["brain"]])
        pipeline.BRAIN_URL = brain.url
        try:
            calls = play_clips(conn, resident, ears=replay_ears(recording),
                               stt_key_name=REPLAY_STT, brain_key_name=REPLAY_BRAIN)
        finally:
            brain.stop()
    print(f"{len(calls)} calls saved, {len(brain.requests)} recorded brain replies served")


if __name__ == "__main__":
    main()
