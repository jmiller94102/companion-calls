"""A3: latency budget, end of her speech to the companion's first audio.

voice/pipeline.py:
  async respond(microphone, speaker) -> result with .heard and .said (text)
  microphone: async iterator of 20 ms chunks, 16 kHz mono 16-bit PCM, silence once she stops
  speaker: async callable (pcm, sample_rate), called as soon as companion audio is ready to play
It uses DEEPGRAM_API_KEY and GROQ_API_KEY from the environment and returns once it has answered.

This test owns the clock: it feeds her audio at real speed and times what comes back, so no
number reported by the code is trusted. Audio is the resident clips of JM's acted recording; the
words to expect come from the saved reply for that recording."""
import asyncio
import collections
import hashlib
import importlib
import json
import math
import os
import re

import numpy
import pytest
import soundfile

from tests.contract.docspec import ROOT
from tests.voice import budgets

GOLDEN = ROOT / "fixtures/golden"
CLIPS = json.loads((GOLDEN / "resident/clips.json").read_text())
REPLY = GOLDEN / "sample_call.deepgram.json"
RATE = 16000
CHUNK = 320  # samples in 20 ms
VOICED_RMS = 500
AUDIBLE_PEAK = 500
TIMEOUT_S = 40


def nearest_rank(samples, percent):
    ordered = sorted(samples)
    return ordered[math.ceil(percent / 100 * len(ordered)) - 1]


def tokens(text):
    return re.sub(r"[^a-z' ]", " ", text.lower().replace("’", "'")).split()


def her_speech(clip):
    """The last TAIL_S of her speech in one clip, and the words said in it."""
    audio, rate = soundfile.read(GOLDEN / "resident" / clip["file"], dtype="int16")
    assert rate == RATE and audio.ndim == 1
    loud = [i for i in range(0, len(audio) - CHUNK, CHUNK)
            if numpy.sqrt(numpy.mean(audio[i:i + CHUNK].astype(float) ** 2)) > VOICED_RMS]
    end = loud[-1] + CHUNK
    start = max(end - int(budgets.TAIL_S * RATE), 0)
    saved = json.loads(REPLY.read_text())["results"]["channels"][0]["alternatives"][0]["words"]
    words = [w["word"] for w in saved
             if clip["start"] + start / RATE <= w["start"] and w["end"] <= clip["start"] + end / RATE + 0.2]
    assert len(words) >= 5
    return audio[start:end], tokens(" ".join(words))


async def replay(pipeline, audio):
    """One replay. Returns (seconds to first audio or inf, result, reply audio, its seconds)."""
    loop = asyncio.get_running_loop()
    started, arrived = [], []

    async def microphone():
        started.append(loop.time())
        sent = 0
        while True:
            await asyncio.sleep(max(started[0] + (sent + CHUNK) / RATE - loop.time(), 0))
            chunk = audio[sent:sent + CHUNK]
            yield numpy.pad(chunk, (0, CHUNK - len(chunk))).astype("int16").tobytes()
            sent += CHUNK

    async def speaker(pcm, sample_rate):
        arrived.append((loop.time(), numpy.frombuffer(pcm, dtype="int16").copy(), sample_rate))

    result = await asyncio.wait_for(pipeline.respond(microphone(), speaker), TIMEOUT_S)
    assert started, "the pipeline never listened"
    end = started[0] + len(audio) / RATE

    def audible(samples):
        return numpy.flatnonzero(numpy.abs(samples.astype(int)) > AUDIBLE_PEAK)

    talked_over = any(end - budgets.QUIET_S < at <= end and len(audible(s)) for at, s, _ in arrived)
    latency, playing_until, reply, seconds = math.inf, 0.0, [], 0.0
    for at, samples, sample_rate in arrived:
        if at <= end:
            continue
        reply.append(samples)
        seconds += len(samples) / sample_rate
        begins = max(at, playing_until)
        playing_until = begins + len(samples) / sample_rate
        if math.isinf(latency) and len(audible(samples)):
            latency = begins + audible(samples)[0] / sample_rate - end
    voice = numpy.concatenate(reply) if reply else numpy.zeros(0, "int16")
    return (math.inf if talked_over else latency), result, voice, seconds


def test_the_p95_is_nearest_rank():
    assert nearest_rank(range(1, 21), 95) == 19
    assert nearest_rank([3, 1, 2], 95) == 3
    assert nearest_rank([0.5] * 18 + [9, 9], 95) == 9
    assert nearest_rank([0.5] * 19 + [9], 95) == 0.5


def require_golden(*paths):
    """Skip with the approved reason while a purged golden fixture is missing (DECISIONS
    2026-12-20). A skip never counts as a pass for a locked check; STRICT_CHECKS and the
    secrets sentinel accept only this reason, and only while the named file is absent."""
    for path in paths:
        if not path.exists():
            pytest.skip(f"GOLDEN FIXTURE ABSENT: {path.relative_to(ROOT)} is not in this checkout; "
                        "this check cannot run without the purged golden fixture")


@pytest.mark.live
def test_first_audio_is_within_budget():
    require_golden(REPLY)
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    for name in ("DEEPGRAM_API_KEY", "GROQ_API_KEY"):
        present = bool(os.environ.get(name, "").strip())
        assert present, f"{name} is empty: paste the TEST key into .env"
    pipeline = importlib.import_module("voice.pipeline")

    latencies, said, voices = [], set(), set()
    for number in range(budgets.REPLAYS):
        clip = CLIPS[number % len(CLIPS)]
        audio, words = her_speech(clip)
        latency, result, voice, seconds = asyncio.run(replay(pipeline, audio))
        print(f"replay {number + 1:2} {clip['file']}: {latency:.3f} s; said: {result.said!r}", flush=True)

        heard = collections.Counter(tokens(result.heard))
        recall = sum((heard & collections.Counter(words)).values()) / len(words)
        assert recall >= budgets.MIN_WORD_RECALL, f"heard {result.heard!r} of {' '.join(words)!r}"
        assert set(words[-3:]) & set(heard), f"her last words were not heard: {result.heard!r}"
        assert result.said.strip(), "the companion said nothing"
        if not math.isinf(latency):
            assert seconds >= 0.5, "too little audio to be a reply"
        latencies.append(latency)
        # p95 of 20 allows one replay over the budget: at the second, stop and spend no more quota.
        assert sum(x > budgets.P95_BUDGET_S for x in latencies) < 2, \
            f"a second replay is over {budgets.P95_BUDGET_S} s: {[round(x, 3) for x in latencies]}"
        said.add(result.said.strip())
        voices.add(hashlib.sha256(voice.tobytes()).hexdigest())

    assert len(latencies) >= budgets.MIN_SAMPLES
    p95 = nearest_rank(latencies, 95)
    print(f"p50 {nearest_rank(latencies, 50):.3f} s, p95 {p95:.3f} s over {len(latencies)}")
    assert p95 <= budgets.P95_BUDGET_S, f"p95 {p95:.3f} s of {[round(x, 3) for x in latencies]}"
    assert len(said) >= 5 and len(voices) >= 5, "the replies do not depend on what she said"
