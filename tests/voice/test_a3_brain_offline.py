"""A3, offline: the brain's request, its failures and the spoken fallback.

The brain is a small server on this Mac and speech-to-text is a stand-in, so nothing is sent
anywhere and no key is used. Voice activity, the turn model and the voice are the real ones."""
import asyncio
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from pipecat.frames.frames import TranscriptionFrame, VADUserStoppedSpeakingFrame
from pipecat.processors.frame_processor import FrameProcessor

from tests.voice import test_a3_latency as locked
from voice import pipeline

TOKEN = "fake-token-only-for-this-test"
HEARD = "i walked down to the garden this morning"
LIMITED = (429, "Rate limit reached", {"retry-after": "1"})
USED_UP = (429, "Rate limit reached", {"retry-after": "900"})
BROKEN = (500, f"server error {TOKEN}", {})
EMPTY = (200, "   ", {})


class FakeBrain:
    """Answers like Groq's chat endpoint. `script` holds the next answers; the last one repeats."""

    def __init__(self):
        self.requests, self.script = [], [(200, "Oh, how lovely. What did you see there?", {})]
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers["content-length"]))
                fake.requests.append((self.path, json.loads(body)))
                script = fake.script
                status, text, headers = script.pop(0) if len(script) > 1 else script[0]
                answer = {"error": {"message": text}} if status != 200 else {
                    "id": "x", "object": "chat.completion", "created": 1, "model": "m",
                    "choices": [{"index": 0, "finish_reason": "stop",
                                 "message": {"role": "assistant", "content": text}}]}
                raw = json.dumps(answer).encode()
                self.send_response(status)
                for name, value in {**headers, "content-type": "application/json",
                                    "content-length": str(len(raw))}.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(raw)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/openai/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def brain(monkeypatch):
    fake = FakeBrain()
    monkeypatch.setattr(pipeline, "BRAIN_URL", fake.url)
    monkeypatch.setattr(pipeline, "_pace", pipeline.Pace())
    monkeypatch.setenv("FAKE_BRAIN_TOKEN", TOKEN)
    yield fake
    fake.server.shutdown()


def drafter(ended=None):
    """A Brain outside a pipeline, and the frames it pushes."""
    made, pushed = pipeline.Brain(None, "FAKE_BRAIN_TOKEN"), []

    async def push(frame, *args):
        pushed.append(frame)

    made.push_frame, made._ended = push, ended
    return made, pushed


def text_of(pushed):
    return [f.text for f in pushed if isinstance(f, pipeline.LLMTextFrame)]


def reply_to_her(made):
    asyncio.run(made._reply(1, [{"role": "user", "content": HEARD}]))


def test_the_request_is_the_prompt_then_the_turns(brain, monkeypatch):
    # Independent of the developer's .env: the A10 settings are off for this check.
    for name in ("SPEAKING_STYLE", "BRAIN_PROVIDER", "FIREWORKS_BRAIN_MODEL",
                 "FIREWORKS_REASONING_EFFORT", "LONGEST_PAUSE_S", "STT_PROVIDER", "TTS_PROVIDER"):
        monkeypatch.delenv(name, raising=False)
    turns = [{"role": "user", "content": "Hello there."},
             {"role": "assistant", "content": "Hello."},
             {"role": "user", "content": HEARD}]
    made, _ = drafter()
    assert asyncio.run(made._write(turns)).startswith("Oh, how lovely.")
    [(path, body)] = brain.requests
    assert path == "/openai/v1/chat/completions"
    assert body == {"model": "openai/gpt-oss-20b", "temperature": 0.6, "max_tokens": 400,
                    "reasoning_effort": "low",
                    "messages": [{"role": "system", "content": pipeline.PROMPT}, *turns]}
    assert len(json.dumps(body)) < 1500, "Groq counts tokens a minute too"


@pytest.mark.parametrize("first", [LIMITED, EMPTY])
def test_a_finished_turn_tries_once_more(brain, first):
    brain.script = [first, *brain.script]
    made, pushed = drafter(ended=1)
    reply_to_her(made)
    assert len(brain.requests) == 2 and made.failure is None
    assert text_of(pushed)[0].startswith("Oh, how lovely.")


@pytest.mark.parametrize("answer, requests", [(USED_UP, 1), (BROKEN, 2), (EMPTY, 2)])
def test_a_finished_turn_that_fails_gets_the_fallback(brain, answer, requests):
    brain.script = [answer]
    made, pushed = drafter(ended=1)
    reply_to_her(made)
    assert len(brain.requests) == requests
    assert text_of(pushed) == [pipeline.FALLBACK]
    assert made.failure.startswith("brain: ") and TOKEN not in made.failure


def test_a_brain_that_hangs_is_given_up_on(brain, monkeypatch):
    monkeypatch.setattr(pipeline, "BRAIN_DEADLINE_S", 0.2)
    made, pushed = drafter(ended=1)

    async def hang(messages):
        await asyncio.sleep(30)

    made._write = hang
    began = time.monotonic()
    reply_to_her(made)
    assert time.monotonic() - began < 2 and text_of(pushed) == [pipeline.FALLBACK]


def test_a_failed_draft_is_silent_and_asks_once(brain):
    brain.script = [LIMITED]
    made, pushed = drafter()
    reply_to_her(made)
    assert len(brain.requests) == 1 and pushed == [] and made.failure is None


def test_a_draft_that_fails_after_her_turn_ended_still_answers(brain):
    made, pushed = drafter()
    real = made._write

    async def fail_once_as_her_turn_ends(messages):
        made._write, made._ended = real, 1
        raise OSError("lost")

    made._write = fail_once_as_her_turn_ends
    reply_to_her(made)
    assert text_of(pushed)[0].startswith("Oh, how lovely.") and made.failure is None


@pytest.mark.parametrize("per_turn", [2, 3, 4])
def test_the_pace_stays_within_the_brains_minute(monkeypatch, per_turn):
    """20 turns of 10 s each, as the latency check makes them, on a clock that only we move."""
    clock, sent, waits = [1000.0], [], []

    async def sleep(seconds):
        waits.append(seconds)
        clock[0] += seconds

    monkeypatch.setattr(pipeline.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(pipeline.asyncio, "sleep", sleep)
    pace = pipeline.Pace()

    async def calls():
        for _ in range(20):
            await pace.wait()
            for _ in range(per_turn):
                clock[0] += 2
                pace.spend()
                sent.append(clock[0])
            clock[0] += 10 - 2 * per_turn

    asyncio.run(calls())
    assert max(sum(1 for t in sent if a <= t < a + 60) for a in sent) <= 10
    assert max(waits) <= pipeline.LONGEST_WAIT_S, "the latency check gives a replay 40 s"


def test_the_first_words_are_spoken_before_she_is_heard(monkeypatch):
    monkeypatch.setattr(pipeline, "_warmed", False)
    asyncio.run(pipeline._warm_up())
    assert pipeline._warmed


class FakeEars(FrameProcessor):
    """Stands in for Deepgram: the same words each time she stops."""

    Settings = pipeline.DeepgramSTTService.Settings

    def __init__(self, **kwargs):
        super().__init__()

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        await self.push_frame(frame, direction)
        if isinstance(frame, VADUserStoppedSpeakingFrame):
            await self.push_frame(TranscriptionFrame(HEARD, "", "2026-01-01T00:00:00Z"))


def one_replay(monkeypatch):
    """One replay on the locked test's own clock. Returns (its outcome, bytes she heard)."""
    monkeypatch.setattr(pipeline, "Deepgram", FakeEars)
    audio, _ = locked.her_speech(locked.CLIPS[0])
    heard_back = []

    class Offline:
        @staticmethod
        async def respond(microphone, speaker):
            async def keep(pcm, rate):
                heard_back.append(len(pcm))
                await speaker(pcm, rate)

            return await pipeline.respond(microphone, keep, "FAKE_EARS_TOKEN", "FAKE_BRAIN_TOKEN")

    try:
        outcome = asyncio.run(locked.replay(Offline, audio))
    except pipeline.BrainFailed as error:
        outcome = error
    return outcome, sum(heard_back)


def no_a10_env(monkeypatch):
    # Independent of the developer's .env: the A10 settings are off for this check.
    for name in ("SPEAKING_STYLE", "BRAIN_PROVIDER", "FIREWORKS_BRAIN_MODEL",
                 "FIREWORKS_REASONING_EFFORT", "LONGEST_PAUSE_S", "STT_PROVIDER", "TTS_PROVIDER"):
        monkeypatch.delenv(name, raising=False)


def test_a_replay_with_a_working_brain_is_a_sample(brain, monkeypatch):
    locked.require_golden(locked.REPLY)
    no_a10_env(monkeypatch)
    (latency, result, _, seconds), _ = one_replay(monkeypatch)
    assert result.said.startswith("Oh, how lovely.") and 0 < latency < 10 and seconds > 0.5


def test_a_replay_with_a_failing_brain_is_never_a_sample(brain, monkeypatch):
    locked.require_golden(locked.REPLY)
    no_a10_env(monkeypatch)
    brain.script = [USED_UP]
    outcome, spoken = one_replay(monkeypatch)
    assert isinstance(outcome, pipeline.BrainFailed), "a fallback was returned as a reply"
    assert outcome.reply.said.split() == pipeline.FALLBACK.split()
    assert spoken > 16000, "she did not hear the fallback"
