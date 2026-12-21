"""A3, offline: the brain's per-minute limit, when drafts come in bursts.

Groq allows 10 requests in any 60 s. The pipeline may send 9, counting every try and every
dropped draft, and a hold must not normally fall between her words and the reply. No network and
no key: the clock and the brain are stand-ins, or a small server on this Mac."""
import asyncio
import types

import pytest
from pipecat.frames.frames import TranscriptionFrame, VADUserStoppedSpeakingFrame
from pipecat.processors.frame_processor import FrameProcessor

from tests.voice import test_a3_latency as locked
from tests.voice.test_a3_brain_offline import HEARD, TOKEN, brain, drafter, text_of  # noqa: F401
from voice import pipeline


def most_in_a_minute(sent):
    return max(sum(1 for t in sent if a <= t < a + 60) for a in sent)


def walk(monkeypatch, drafts_per_turn, seconds_per_call):
    """20 calls back to back through the pipeline's own drafting and pacing, on a clock that
    only we move. Returns (when each request was sent, waits before listening, holds after
    her words)."""
    real_sleep = asyncio.sleep  # only sleep(0): the loop reads the same stopped clock
    clock, sent, waits, holds = [1000.0], [], [], []

    async def sleep(seconds, *args):
        clock[0] += seconds
        await real_sleep(0)

    async def completion(**request):
        sent.append(clock[0])
        for _ in range(12):  # in flight: the next words cancel it here
            await real_sleep(0)
        message = types.SimpleNamespace(content="Oh, how lovely. What did you see?")
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=message)])

    async def until_sent():
        for _ in range(5):
            await real_sleep(0)

    monkeypatch.setattr(pipeline.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(pipeline.asyncio, "sleep", sleep)
    monkeypatch.setattr(pipeline.litellm, "acompletion", completion)
    monkeypatch.setattr(pipeline, "_pace", pipeline.Pace())
    monkeypatch.setenv("FAKE_BRAIN_TOKEN", TOKEN)

    async def calls():
        for call in range(20):
            began = clock[0]
            await pipeline._pace.wait()
            waits.append(clock[0] - began)
            made, pushed = drafter()
            made.create_task = lambda job: asyncio.ensure_future(job)

            async def cancel(task):
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

            made.cancel_task = cancel
            pauses = drafts_per_turn[call % len(drafts_per_turn)]
            for pause in range(pauses):
                words = f"{HEARD} and then {pause}"
                await made._start(words, [{"role": "user", "content": words}])
                await until_sent()
                clock[0] += 6 / max(pauses, 1)  # past DRAFT_AFTER_S, so it goes out
                await until_sent()
            ended = clock[0]
            last = [{"role": "user", "content": HEARD + " at last"}]
            await made._start(HEARD + " at last", last, turn_over=True)
            await made._draft
            holds.append(sent[-1] - ended)
            assert made.failure is None and text_of(pushed)[-1].startswith("Oh, how lovely.")
            clock[0] = began + waits[-1] + seconds_per_call

    asyncio.run(calls())
    return sent, waits, holds


@pytest.mark.parametrize("seconds_per_call", [9, 11, 14])
@pytest.mark.parametrize("drafts_per_turn", [[1], [2, 5, 3], [4], [5], [12], [0, 12, 12]])
def test_twenty_calls_never_pass_the_limit_and_never_hold_her(monkeypatch, drafts_per_turn,
                                                              seconds_per_call):
    sent, waits, holds = walk(monkeypatch, drafts_per_turn, seconds_per_call)
    assert most_in_a_minute(sent) <= pipeline.MOST_PER_MINUTE == 9
    assert holds == [0] * 20, "a request waited after her words"
    assert max(waits) <= pipeline.LONGEST_WAIT_S
    assert max(waits) + seconds_per_call <= locked.TIMEOUT_S - 2
    assert len(sent) <= 20 * pipeline.TURN_REQUESTS


def test_a_full_window_is_waited_out_and_then_answered(brain, monkeypatch):
    monkeypatch.setattr(pipeline, "WINDOW_S", 3)
    monkeypatch.setattr(pipeline, "BRAIN_DEADLINE_S", 2)  # shorter than the hold
    for _ in range(pipeline.MOST_PER_MINUTE):
        pipeline._pace.spend()
    made, pushed = drafter(ended=1)

    async def answer():
        began = asyncio.get_running_loop().time()
        await made._reply(1, [{"role": "user", "content": HEARD}])
        return asyncio.get_running_loop().time() - began

    assert asyncio.run(answer()) >= 2.8, "a tenth request went out at once"
    assert made.failure is None and text_of(pushed)[0].startswith("Oh, how lovely.")
    assert len(brain.requests) == 1


def test_a_per_minute_refusal_is_waited_out(brain, monkeypatch):
    monkeypatch.setattr(pipeline, "BRAIN_DEADLINE_S", 2)
    brain.script = [(429, "Rate limit reached", {"retry-after": "3"}), *brain.script]
    made, pushed = drafter(ended=1)
    asyncio.run(made._reply(1, [{"role": "user", "content": HEARD}]))
    assert made.failure is None and len(brain.requests) == 2
    assert text_of(pushed)[0].startswith("Oh, how lovely.")


@pytest.mark.parametrize("retry_after, held", [("20", True), ("900", False)])
def test_a_refused_draft_holds_the_next_call_only_for_a_per_minute_limit(brain, retry_after, held):
    brain.script = [(429, "Rate limit reached", {"retry-after": retry_after})]
    made, pushed = drafter()
    asyncio.run(made._reply(1, [{"role": "user", "content": HEARD}]))
    assert pushed == [] and len(brain.requests) == 1
    assert (15 < pipeline._pace.free_in(1) <= 20) == held


class ChattyEars(FrameProcessor):
    """Stands in for Deepgram, and hears a little more six times at her first pause."""

    Settings = pipeline.DeepgramSTTService.Settings

    def __init__(self, **kwargs):
        super().__init__()
        self._pieces = 6

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        await self.push_frame(frame, direction)
        if isinstance(frame, VADUserStoppedSpeakingFrame):
            pieces, self._pieces = self._pieces, 1
            for _ in range(pieces):
                await self.push_frame(TranscriptionFrame(HEARD, "", "2026-01-01T00:00:00Z"))
                await asyncio.sleep(0.04)


def test_words_heard_in_a_burst_cost_one_draft(brain, monkeypatch):
    locked.require_golden(locked.REPLY)
    # Independent of the developer's .env: the A10 settings are off for this check.
    for name in ("SPEAKING_STYLE", "BRAIN_PROVIDER", "FIREWORKS_BRAIN_MODEL",
                 "FIREWORKS_REASONING_EFFORT", "LONGEST_PAUSE_S", "STT_PROVIDER", "TTS_PROVIDER"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(pipeline, "Deepgram", ChattyEars)
    audio, _ = locked.her_speech(locked.CLIPS[0])
    offline = types.SimpleNamespace(respond=lambda microphone, speaker: pipeline.respond(
        microphone, speaker, "FAKE_EARS_TOKEN", "FAKE_BRAIN_TOKEN"))
    latency, result, _, _ = asyncio.run(locked.replay(offline, audio))
    assert result.said.startswith("Oh, how lovely.") and 0 < latency < 10
    # the burst's draft, and at most one for each of the two turns her last pause can make
    assert 1 <= len(brain.requests) <= 3, "the six pieces of the burst each cost a request"


def test_the_end_of_her_turn_sends_a_waiting_draft_at_once(brain, monkeypatch):
    monkeypatch.setattr(pipeline, "DRAFT_AFTER_S", 30)

    async def ends():
        made, pushed = drafter()
        made.create_task = lambda job: asyncio.ensure_future(job)
        await made._start(HEARD, [{"role": "user", "content": HEARD}])
        await asyncio.sleep(0.05)
        assert brain.requests == []
        made._ended = made._number
        made._over.set()
        await asyncio.wait_for(made._draft, 5)
        return pushed

    assert text_of(asyncio.run(ends()))[0].startswith("Oh, how lovely.")
    assert len(brain.requests) == 1


def test_a_draft_with_only_the_answers_room_left_is_not_sent(brain):
    for _ in range(pipeline.MOST_PER_MINUTE - 1):
        pipeline._pace.spend()
    made, pushed = drafter()
    made._drafted = HEARD
    asyncio.run(made._reply(1, [{"role": "user", "content": HEARD}]))
    assert brain.requests == [] and pushed == []
    assert made._drafted is None, "the finished turn would take this for drafted and stay silent"


@pytest.mark.parametrize("turns, sent", [(1, 1), (2, 0)])
def test_only_the_first_answer_is_sent_at_once(brain, monkeypatch, turns, sent):
    """Words that arrive after her turn open another turn, and more may follow in a moment."""
    monkeypatch.setattr(pipeline, "DRAFT_AFTER_S", 30)
    made, _ = drafter(ended=1)
    made._turns = turns

    async def replaced_after_a_second():
        answer = asyncio.ensure_future(made._reply(1, [{"role": "user", "content": HEARD}]))
        await asyncio.wait([answer], timeout=1)
        answer.cancel()
        await asyncio.gather(answer, return_exceptions=True)

    asyncio.run(replaced_after_a_second())
    assert len(brain.requests) == sent
