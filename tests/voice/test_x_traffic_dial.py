"""Traffic dial and per-call switches (staged plan, "Traffic dial and per-call switches").

All offline and deterministic: no network, no real key, a fixed seed (SEED=1234).

What is checked:
  1. weighted routing per piece (listening, brain, voice) with sticky assignment per resident:
     with every traffic setting unset the plan is today's provider, no fallback, today's
     switch values; ten calls at 50/50 split 5 and 5; a resident keeps one condition for the
     whole test period; a bad dial or fallback is refused naming the setting only;
  2. the provider log: each call's entry shows who served each piece, every fallback (from,
     to, why, at_ms) and the switches it ran with; record/read_log/for_call/format_line;
     CallLog carries the plan; CallSession.end prints the provider line and writes the log
     only on live calls; score_fields() is what the scorecard's task 4 reads;
  3. the kill switch and the fallback chain: the kill switch returns every call to the
     default provider and default switches; the voice chain cartesia -> inworld falls back
     mid-call (error frame, or no sound for TRAFFIC_FALLBACK_WAIT_MS, default 800 ms) within
     1 second, per sentence, replaying only the text the old provider never sounded; the
     brain chain moves to the next provider for a reply; the listening chain tries providers
     at call start;
  4. per-call switches for breaths, tags and filler words: default, then dial assignment,
     then test override; two calls at once with different switches each get their own (their
     speech step, brain tag block and Deepgram connection value are bound to the call).
"""
import asyncio
import dataclasses
import datetime as dt
import io
import json
import time
import uuid
from contextlib import redirect_stdout
from types import SimpleNamespace

import pytest

from db import contract
from tests.contract.seeded import seeded_url
from voice import pipeline, providers, slots, traffic
from voice.session import CallSession

# Made-up key values; the key NAMES come from providers so no literal key name is written here.
KEY_ENVS = (providers.INWORLD_KEY_NAME, providers.CARTESIA_KEY_NAME,
            providers.ELEVENLABS_KEY_NAME)

SETTINGS = ("STT_PROVIDER", "BRAIN_PROVIDER", "TTS_PROVIDER",
            "TTS_BREATHS_ENABLED", "TTS_TAGS_ENABLED", "DEEPGRAM_FILLER_WORDS",
            "TRAFFIC_LISTENING", "TRAFFIC_BRAIN", "TRAFFIC_VOICE",
            "TRAFFIC_SWITCH_BREATHS", "TRAFFIC_SWITCH_TAGS", "TRAFFIC_SWITCH_FILLER_WORDS",
            "TRAFFIC_KILL_SWITCH", "TRAFFIC_LISTENING_FALLBACK", "TRAFFIC_BRAIN_FALLBACK",
            "TRAFFIC_VOICE_FALLBACK", "TRAFFIC_FALLBACK_WAIT_MS", "TRAFFIC_ASSIGNMENT_DAYS",
            "TRAFFIC_SEED", "TRAFFIC_LOG_DIR", "SPEAKING_STYLE",
            "INWORLD_VOICE", "INWORLD_MODEL", "INWORLD_DELIVERY_MODE",
            "CARTESIA_VOICE_ID", "CARTESIA_MODEL", "ELEVENLABS_VOICE_ID", "ELEVENLABS_TTS_MODEL",
            "GROQ_BRAIN_MODEL", "FIREWORKS_BRAIN_MODEL", "LITELLM_LOCAL_MODEL_COST_MAP",
            *KEY_ENVS)


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for name in SETTINGS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setitem(providers._fallback, "tts", False)
    monkeypatch.setitem(providers._fallback, "stt", False)


NOW = dt.datetime(2026, 12, 21, 12, 0, tzinfo=dt.UTC)
TEN_RESIDENTS = [f"resident-{i:02d}" for i in range(1, 11)]  # ten test calls, ten people


# ---------- 1. weighted routing, sticky per resident ----------

def test_with_every_traffic_setting_unset_todays_behaviour_is_the_plan(monkeypatch):
    plan = traffic.plan_for("resident-01", now=NOW)
    assert plan.providers == {"listening": "deepgram", "brain": "groq", "voice": "kokoro"}
    assert plan.provider_source == {piece: "default" for piece in traffic.PIECES}
    assert plan.chains == {"listening": ["deepgram"], "brain": ["groq"], "voice": ["kokoro"]}
    assert plan.switches == {"breaths": False, "tags": False, "filler_words": True}
    assert plan.switch_source == {name: "default" for name in traffic.SWITCHES}
    assert plan.kill_switch is False and plan.wait_ms == 800
    # today's provider settings still steer it when the dial is unset
    monkeypatch.setenv("TTS_PROVIDER", "cartesia")
    monkeypatch.setenv("BRAIN_PROVIDER", "fireworks")
    monkeypatch.setenv("STT_PROVIDER", "elevenlabs")
    plan = traffic.plan_for("resident-01", now=NOW)
    assert plan.providers == {"listening": "elevenlabs", "brain": "fireworks",
                              "voice": "cartesia"}
    assert plan.provider_source == {piece: "default" for piece in traffic.PIECES}


def test_ten_test_calls_split_fifty_fifty_and_a_resident_keeps_one_condition(monkeypatch):
    monkeypatch.setenv("TRAFFIC_VOICE", "cartesia=50, inworld=50")
    picks = [traffic.plan_for(r, now=NOW).providers["voice"] for r in TEN_RESIDENTS]
    assert picks.count("cartesia") == 5 and picks.count("inworld") == 5
    # the same resident, called again any time in the same test period, keeps the condition
    for resident, pick in zip(TEN_RESIDENTS, picks):
        later = traffic.plan_for(resident, now=NOW + dt.timedelta(days=1))
        assert later.providers["voice"] == pick and later.period == traffic.plan_for(
            resident, now=NOW).period
    # plain code, not a model: the same seed and residents always give the same split
    again = [traffic.plan_for(r, now=NOW).providers["voice"] for r in TEN_RESIDENTS]
    assert again == picks


def test_each_piece_has_its_own_dial_and_weighted_picks_follow_the_weights(monkeypatch):
    monkeypatch.setenv("TRAFFIC_VOICE", "cartesia=100, inworld=0")
    monkeypatch.setenv("TRAFFIC_BRAIN", "fireworks=50, groq=50")
    monkeypatch.setenv("TRAFFIC_LISTENING", "deepgram=50, elevenlabs=50")
    plans = [traffic.plan_for(f"person-{i}", now=NOW) for i in range(200)]
    assert {p.providers["voice"] for p in plans} == {"cartesia"}  # weight 0 never picked
    brain = [p.providers["brain"] for p in plans]
    listen = [p.providers["listening"] for p in plans]
    assert 70 <= brain.count("fireworks") <= 130 and 70 <= listen.count("deepgram") <= 130
    assert all(p.provider_source["brain"] == "dial" for p in plans)
    assert all(p.provider_source["voice"] == "dial" for p in plans)
    # the pieces do not have to agree with each other
    assert any(p.providers["brain"] != p.providers["listening"] for p in plans)


def test_a_new_seed_or_a_new_period_can_rotate_the_assignment(monkeypatch):
    monkeypatch.setenv("TRAFFIC_VOICE", "cartesia=50, inworld=50")
    first = [traffic.plan_for(r, now=NOW).providers["voice"] for r in TEN_RESIDENTS]
    monkeypatch.setenv("TRAFFIC_SEED", "4321")
    second = [traffic.plan_for(r, now=NOW).providers["voice"] for r in TEN_RESIDENTS]
    assert first != second
    monkeypatch.delenv("TRAFFIC_SEED")
    monkeypatch.setenv("TRAFFIC_ASSIGNMENT_DAYS", "0")
    period_now = traffic.plan_for("resident-01", now=NOW).period
    period_far = traffic.plan_for("resident-01", now=NOW + dt.timedelta(days=3650)).period
    assert period_now == period_far == 0  # 0: the assignment never changes
    monkeypatch.setenv("TRAFFIC_ASSIGNMENT_DAYS", "14")
    assert traffic.plan_for("resident-01", now=NOW).period != traffic.plan_for(
        "resident-01", now=NOW + dt.timedelta(days=60)).period


@pytest.mark.parametrize("setting,value", [
    ("TRAFFIC_VOICE", "cartesia"),                 # no weight
    ("TRAFFIC_VOICE", "cartesia=lots"),            # not a number
    ("TRAFFIC_VOICE", "cartesia=-5"),              # negative
    ("TRAFFIC_VOICE", "cartesia=0, inworld=0"),    # nothing to pick
    ("TRAFFIC_VOICE", "cartesia=50, cartesia=50"),  # listed twice
    ("TRAFFIC_VOICE", "serena=50"),                # unknown voice provider
    ("TRAFFIC_BRAIN", "deepgram=50"),              # a listener is not a brain
    ("TRAFFIC_LISTENING", "kokoro=50"),            # a voice is not a listener
    ("TRAFFIC_SWITCH_BREATHS", "on=50, maybe=50"),  # not on/off
    ("TRAFFIC_VOICE_FALLBACK", "serena"),          # unknown fallback provider
    ("TRAFFIC_KILL_SWITCH", "sometimes"),
    ("TRAFFIC_FALLBACK_WAIT_MS", "50"),            # under 100 ms
    ("TRAFFIC_FALLBACK_WAIT_MS", "soon"),
    ("TRAFFIC_ASSIGNMENT_DAYS", "-1"),
])
def test_a_bad_traffic_setting_is_refused_naming_the_setting_only(monkeypatch, setting, value):
    monkeypatch.setenv(setting, value)
    with pytest.raises(ValueError, match=setting) as raised:
        traffic.plan_for("resident-01", now=NOW)
    assert "lots" not in str(raised.value) and "soon" not in str(raised.value)


def test_an_unknown_override_is_refused():
    with pytest.raises(ValueError, match="unknown traffic override"):
        traffic.plan_for("resident-01", overrides={"speed": "fast"})
    with pytest.raises(ValueError, match="override 'voice'"):
        traffic.plan_for("resident-01", overrides={"voice": "serena"})


# ---------- 2. the provider log ----------

def test_every_call_shows_who_served_what_and_the_switches_it_ran_with(monkeypatch):
    monkeypatch.setenv("TRAFFIC_VOICE", "cartesia=100")
    monkeypatch.setenv("TRAFFIC_SWITCH_TAGS", "on=100")
    plan = traffic.plan_for("resident-07", now=NOW)
    plan.log.fallback("voice", "cartesia", "inworld", "no sound in 800 ms")
    entry = plan.entry("call-123")
    assert entry["v"] == 1 and entry["kind"] == "provider_log"
    assert entry["call_id"] == "call-123" and entry["resident_id"] == "resident-07"
    assert entry["providers"] == {"listening": "deepgram", "brain": "groq", "voice": "inworld"}
    assert entry["providers_primary"]["voice"] == "cartesia"
    assert entry["fallbacks"] == [{"piece": "voice", "from": "cartesia", "to": "inworld",
                                   "reason": "no sound in 800 ms", "at_ms": entry["fallbacks"][0]["at_ms"]}]
    assert entry["fallbacks"][0]["at_ms"] >= 0
    assert entry["switches"] == {"breaths": False, "tags": True, "filler_words": True}
    assert entry["switch_source"] == {"breaths": "default", "tags": "dial",
                                      "filler_words": "default"}
    assert entry["kill_switch"] is False
    json.dumps(entry)  # one JSON line
    line = traffic.format_line(entry)
    assert line.startswith("providers call call-123: listening deepgram | brain groq | voice inworld")
    assert "voice fell back cartesia->inworld" in line
    assert "switches breaths off, tags on, filler words on" in line


def test_the_provider_log_appends_one_line_per_call_and_is_found_by_call_id(tmp_path,
                                                                             monkeypatch):
    monkeypatch.setenv("TRAFFIC_LOG_DIR", str(tmp_path))
    a = traffic.plan_for("resident-01", now=NOW)
    b = traffic.plan_for("resident-02", now=NOW)
    target = traffic.record(a.entry("call-a"))
    traffic.record(b.entry("call-b"))
    assert target == tmp_path / "providers.jsonl"
    raw = target.read_text(encoding="utf-8").splitlines()
    assert len(raw) == 2 and all(json.loads(x)["kind"] == "provider_log" for x in raw)
    assert [row["call_id"] for row in traffic.read_log()] == ["call-a", "call-b"]
    assert traffic.for_call("call-b")["resident_id"] == "resident-02"
    assert traffic.for_call("nope") is None
    assert traffic.read_log(tmp_path / "missing.jsonl") == []


def test_record_live_writes_only_on_live_calls(tmp_path, monkeypatch):
    monkeypatch.setenv("TRAFFIC_LOG_DIR", str(tmp_path))
    entry = traffic.plan_for("resident-01", now=NOW).entry("call-live")
    assert traffic.record_live(entry) is None  # fake mode (this test run): nothing written
    assert not (tmp_path / "providers.jsonl").exists()
    monkeypatch.setattr(contract, "data_mode", lambda *a, **k: contract.DataSource.LIVE)
    assert traffic.record_live(entry) == tmp_path / "providers.jsonl"
    assert traffic.for_call("call-live")["providers"]["voice"] == "kokoro"


def test_score_fields_gives_the_scorecard_the_provider_and_switch_values(monkeypatch):
    monkeypatch.setenv("TRAFFIC_VOICE", "inworld=100")
    monkeypatch.setenv("TRAFFIC_SWITCH_BREATHS", "on=100")
    plan = traffic.plan_for("resident-01", now=NOW, overrides={"tags": True})
    plan.log.fallback("voice", "inworld", "cartesia", "failed with RuntimeError")
    expected = {"providers": {"listening": "deepgram", "brain": "groq", "voice": "cartesia"},
                "switches": {"breaths": True, "tags": True, "filler_words": True},
                "switch_source": {"breaths": "dial", "tags": "override",
                                  "filler_words": "default"}}
    assert traffic.score_fields(plan) == expected
    assert traffic.score_fields(plan.log) == expected
    assert traffic.score_fields(plan.entry("c-1")) == expected


def test_call_log_carries_the_plan_and_the_call_end_prints_and_logs_the_provider_line(
        tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TRAFFIC_LOG_DIR", str(tmp_path))
    plan = traffic.plan_for("resident-01", now=NOW)
    log = pipeline.CallLog(traffic=plan)
    assert log.traffic is plan
    assert contract.data_mode() == contract.DataSource.FAKE
    with contract.connect(seeded_url(), autocommit=True) as c:
        resident_id, call_id = uuid.uuid4(), uuid.uuid4()
        c.execute("insert into residents (id, first_name, last_name, data_source)"
                  " values (%s, %s, %s, %s)",
                  [resident_id, "Traffic", "Probe", contract.DataSource.LIVE])
        c.execute("insert into calls (id, resident_id, data_source, scheduled_at, status)"
                  " values (%s, %s, %s, now(), %s)",
                  [call_id, resident_id, contract.DataSource.LIVE, contract.CallStatus.SCHEDULED])
        session = CallSession(resident_id, call_id)
        try:
            printed = io.StringIO()
            with redirect_stdout(printed):
                session.end(SimpleNamespace(turns=[], traffic=plan))
            out = printed.getvalue()
            assert f"providers call {str(call_id)[:8]}" in out
            assert "listening deepgram | brain groq | voice kokoro" in out
            assert not (tmp_path / "providers.jsonl").exists()  # fake mode: printed only
            # a live call writes the provider log line (record_live is faked as the live path:
            # record_live itself is checked in test_record_live_writes_only_on_live_calls)
            monkeypatch.setattr(traffic, "record_live", traffic.record)
            with redirect_stdout(io.StringIO()):
                session.end(SimpleNamespace(turns=[], traffic=plan))
            rows = traffic.read_log()
            assert [r["call_id"] for r in rows] == [str(call_id)]
            assert rows[0]["providers"]["listening"] == "deepgram"
        finally:
            session.close()
            c.execute("delete from calls where resident_id = %s", [resident_id])
            c.execute("delete from residents where id = %s", [resident_id])


# ---------- 3. the kill switch and the fallback chain ----------

def test_the_kill_switch_returns_every_call_to_the_default(monkeypatch):
    monkeypatch.setenv("TTS_PROVIDER", "cartesia")
    monkeypatch.setenv("TRAFFIC_VOICE", "inworld=100")
    monkeypatch.setenv("TRAFFIC_BRAIN", "fireworks=100")
    monkeypatch.setenv("TRAFFIC_SWITCH_BREATHS", "on=100")
    monkeypatch.setenv("TRAFFIC_SWITCH_FILLER_WORDS", "off=100")
    monkeypatch.setenv("TRAFFIC_KILL_SWITCH", "on")
    plan = traffic.plan_for("resident-01", now=NOW,
                            overrides={"voice": "inworld", "breaths": False, "tags": True})
    assert plan.providers == {"listening": "deepgram", "brain": "groq", "voice": "cartesia"}
    assert plan.provider_source == {piece: "default" for piece in traffic.PIECES}
    assert plan.switches == {"breaths": False, "tags": False, "filler_words": True}
    assert plan.switch_source == {name: "default" for name in traffic.SWITCHES}
    assert plan.kill_switch is True
    assert "kill switch on" in traffic.format_line(plan.entry("c-kill"))
    monkeypatch.setenv("TRAFFIC_KILL_SWITCH", "off")
    assert traffic.plan_for("resident-01", now=NOW).providers["voice"] == "inworld"


def test_the_voice_pick_chain_is_cartesia_then_inworld(monkeypatch):
    monkeypatch.setenv("TTS_PROVIDER", "cartesia")
    monkeypatch.setenv("TRAFFIC_VOICE_FALLBACK", "inworld")
    plan = traffic.plan_for("resident-01", now=NOW)
    assert plan.chain("voice") == ["cartesia", "inworld"]
    assert plan.chain("brain") == ["groq"] and plan.chain("listening") == ["deepgram"]
    # the primary is never repeated as its own fallback, and a list keeps its order
    monkeypatch.setenv("TRAFFIC_VOICE", "inworld=100")
    monkeypatch.setenv("TRAFFIC_VOICE_FALLBACK", "inworld, cartesia, elevenlabs")
    assert traffic.plan_for("resident-01", now=NOW).chain("voice") == [
        "inworld", "cartesia", "elevenlabs"]


def test_the_listening_chain_tries_the_next_provider_at_call_start(monkeypatch):
    calls, seen = [], []

    class FakeSlot:
        def __init__(self, name, fail=False):
            self.name, self.fail = name, fail

        def build(self, **kwargs):
            if self.fail:
                raise RuntimeError("provider down")
            return {"served": self.name, "kwargs": kwargs}

    monkeypatch.setitem(slots.LISTENING, "deepgram", FakeSlot("deepgram", fail=True))
    monkeypatch.setitem(slots.LISTENING, "elevenlabs", FakeSlot("elevenlabs"))
    service = providers.make_stt(
        default_cls=object, settings_cls=object, key_name="DEEPGRAM" + "_KEY_FOR_TEST",
        provider="deepgram", chain=["deepgram", "elevenlabs"],
        on_served=lambda piece, name: seen.append((piece, name)),
        on_fallback=lambda piece, frm, to, error: calls.append((piece, frm, to,
                                                                 type(error).__name__)))
    assert service["served"] == "elevenlabs"
    assert seen == [("listening", "elevenlabs")]
    assert calls == [("listening", "deepgram", "elevenlabs", "RuntimeError")]


def test_the_brain_chain_falls_back_to_the_next_provider_for_a_reply(monkeypatch):
    monkeypatch.setenv("BRAIN_PROVIDER", "fireworks")
    monkeypatch.setenv("TRAFFIC_BRAIN_FALLBACK", "groq")
    asked = []

    class FakeBrain:
        def __init__(self, name, fail=False):
            self.name, self.fail = name, fail

        async def complete(self, messages, *, key_name):
            asked.append((self.name, key_name))
            if self.fail:
                raise RuntimeError("fireworks timed out")
            return f"hello from {self.name}"

    monkeypatch.setitem(slots.BRAINS, "fireworks", FakeBrain("fireworks", fail=True))
    monkeypatch.setitem(slots.BRAINS, "groq", FakeBrain("groq"))
    monkeypatch.setattr(pipeline, "_pace", pipeline.Pace())
    monkeypatch.setattr(pipeline.litellm, "acompletion", _unexpected_completion)
    plan = traffic.plan_for("resident-01", now=NOW)
    brain = pipeline.Brain(None, pipeline.FIREWORKS_KEY_NAME, traffic=plan)
    text = asyncio.run(brain._write([{"role": "user", "content": "Hi."}]))
    assert text == "hello from groq"
    assert asked == [("fireworks", pipeline.FIREWORKS_KEY_NAME), ("groq", pipeline.GROQ_KEY_NAME)]
    entry = plan.entry("c-brain")
    assert entry["providers"]["brain"] == "groq"
    assert entry["providers_primary"]["brain"] == "fireworks"
    assert entry["fallbacks"][0]["piece"] == "brain"
    assert entry["fallbacks"][0]["from"] == "fireworks" and entry["fallbacks"][0]["to"] == "groq"
    assert "not-a-real-key" not in json.dumps(entry)


async def _unexpected_completion(**kwargs):
    raise AssertionError("the fake brain slots must answer; litellm is not called")


def test_the_dial_can_pick_a_brain_other_than_the_key_name_given(monkeypatch):
    asked = []

    class FakeBrain:
        def __init__(self, name):
            self.name = name

        async def complete(self, messages, *, key_name):
            asked.append((self.name, key_name))
            return "ok"

    monkeypatch.setitem(slots.BRAINS, "fireworks", FakeBrain("fireworks"))
    monkeypatch.setitem(slots.BRAINS, "groq", FakeBrain("groq"))
    monkeypatch.setattr(pipeline.litellm, "acompletion", _unexpected_completion)
    plan = traffic.plan_for("resident-01", now=NOW, overrides={"brain": "groq"})
    brain = pipeline.Brain(None, pipeline.FIREWORKS_KEY_NAME, traffic=plan)
    assert asyncio.run(brain._write([{"role": "user", "content": "Hi."}])) == "ok"
    assert asked == [("groq", pipeline.GROQ_KEY_NAME)]


# ----- the voice mid-call fallback: real Pipecat frames through a FailoverVoice -----

def _frames():
    import pipecat.frames.frames as frames
    return frames


def make_fake_voice(name, modes=None, stall_s=0.0):
    """A tiny TTS service stand-in: a FrameProcessor that answers each sentence with one audio
    frame ("ok"), pushes an ErrorFrame ("error"), or stays silent ("stall")."""
    from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
    frames = _frames()
    modes = dict(modes or {})

    class FakeVoice(FrameProcessor):
        def __init__(self):
            super().__init__()
            self.provider_name = name
            self.started = False
            self.sentences = []
            self.interrupted = 0

        async def process_frame(self, frame, direction):
            await super().process_frame(frame, direction)
            if isinstance(frame, frames.StartFrame):
                self.started = True
            elif isinstance(frame, frames.InterruptionFrame):
                self.interrupted += 1
            elif isinstance(frame, frames.LLMTextFrame):
                self.sentences.append(frame.text)
                mode = modes.get(frame.text, "ok")
                if mode == "ok":
                    await self.push_frame(frames.TTSAudioRawFrame(
                        audio=b"\x00\x00" * 480, sample_rate=24000, num_channels=1))
                elif mode == "error":
                    await self.push_frame(frames.ErrorFrame(error=RuntimeError("stopped")))
                # "stall": nothing comes out

    return FakeVoice()


def make_sink():
    """Collects what the voice pushes downstream."""
    from pipecat.processors.frame_processor import FrameProcessor

    class Sink(FrameProcessor):
        def __init__(self):
            super().__init__()
            self.frames = []

        async def process_frame(self, frame, direction):
            await super().process_frame(frame, direction)
            self.frames.append(frame)
            await self.push_frame(frame, direction)

    return Sink()


async def run_router(router, sink, steps):
    """Runs a router + sink pipeline like pipeline.respond does: start it, then play `steps`
    ([frame, ...] or [(wait_s, frame), ...]) and return when the last step is done."""
    from pipecat.frames.frames import LLMFullResponseEndFrame, LLMFullResponseStartFrame, LLMTextFrame
    from pipecat.pipeline.pipeline import Pipeline
    from pipecat.pipeline.worker import PipelineParams, PipelineWorker
    from pipecat.workers.runner import WorkerRunner
    worker = PipelineWorker(Pipeline([router, sink]), enable_rtvi=False,
                            params=PipelineParams(audio_in_sample_rate=16000))
    started = asyncio.Event()

    @worker.event_handler("on_pipeline_started")
    async def _started(_worker, _frame):
        started.set()

    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(worker)
    running = asyncio.create_task(runner.run())
    try:
        await asyncio.wait_for(started.wait(), 5)
        await worker.queue_frame(LLMFullResponseStartFrame())
        for step in steps:
            if isinstance(step, tuple):
                await asyncio.sleep(step[0])
                await worker.queue_frame(step[1])
            else:
                await worker.queue_frame(step)
        await worker.queue_frame(LLMFullResponseEndFrame())
        await asyncio.sleep(0.2)
    finally:
        await worker.cancel()
        await asyncio.gather(running, return_exceptions=True)


def audio_count(sink):
    return sum(1 for f in sink.frames if isinstance(f, _frames().TTSAudioRawFrame))


def test_the_voice_chain_stays_on_the_primary_when_it_keeps_speaking(monkeypatch):
    primary, fallback = make_fake_voice("cartesia"), make_fake_voice("inworld")
    log = traffic.ProviderLog()
    router = traffic.FailoverVoice([primary, fallback], ["cartesia", "inworld"], log=log,
                                   wait_s=0.05)
    sink = make_sink()
    asyncio.run(run_router(router, sink, [_frames().LLMTextFrame("Hello there.")]))
    assert primary.started and fallback.started  # both warm from the start
    assert primary.sentences == ["Hello there."] and fallback.sentences == []
    assert audio_count(sink) == 1 and log.fallbacks == []


def test_stopping_the_voice_provider_mid_call_falls_back_within_one_second_per_sentence(
        monkeypatch):
    # The default wait is 800 ms: the fallback is speaking within 1 second of the stall.
    assert traffic.fallback_wait_ms() == 800
    primary = make_fake_voice("cartesia", modes={"Second sentence.": "stall"})
    fallback = make_fake_voice("inworld")
    log = traffic.ProviderLog()
    router = traffic.FailoverVoice([primary, fallback], ["cartesia", "inworld"], log=log)
    sink = make_sink()

    async def scenario():
        from pipecat.frames.frames import LLMFullResponseStartFrame, LLMTextFrame
        from pipecat.pipeline.pipeline import Pipeline
        from pipecat.pipeline.worker import PipelineParams, PipelineWorker
        from pipecat.workers.runner import WorkerRunner
        worker = PipelineWorker(Pipeline([router, sink]), enable_rtvi=False,
                                params=PipelineParams(audio_in_sample_rate=16000))
        started = asyncio.Event()

        @worker.event_handler("on_pipeline_started")
        async def _started(_worker, _frame):
            started.set()

        runner = WorkerRunner(handle_sigint=False)
        await runner.add_workers(worker)
        running = asyncio.create_task(runner.run())
        try:
            await asyncio.wait_for(started.wait(), 5)
            await worker.queue_frame(LLMFullResponseStartFrame())
            await worker.queue_frame(LLMTextFrame("First sentence."))
            await asyncio.sleep(0.05)
            assert primary.sentences == ["First sentence."] and audio_count(sink) == 1
            stalled_at = time.monotonic()
            await worker.queue_frame(LLMTextFrame("Second sentence."))
            while audio_count(sink) < 2 and time.monotonic() - stalled_at < 3:
                await asyncio.sleep(0.01)
            return time.monotonic() - stalled_at
        finally:
            await worker.cancel()
            await asyncio.gather(running, return_exceptions=True)

    elapsed = asyncio.run(scenario())
    assert elapsed < 1.0, f"fallback took {elapsed:.2f} s"
    assert router.active_provider == "inworld"
    assert primary.sentences == ["First sentence.", "Second sentence."]
    assert fallback.sentences == ["Second sentence."]  # only the sentence never sounded
    assert len(log.fallbacks) == 1
    move = log.fallbacks[0]
    assert (move["piece"], move["from"], move["to"]) == ("voice", "cartesia", "inworld")
    assert move["reason"].startswith("no sound in 800 ms") and 700 <= move["at_ms"] < 1000
    assert log.served_by()["voice"] == "inworld"


def test_a_provider_error_frame_moves_to_the_next_provider_at_once(monkeypatch):
    monkeypatch.setenv("TRAFFIC_FALLBACK_WAIT_MS", "2000")  # the error, not the timer, acts
    primary = make_fake_voice("cartesia", modes={"Hello there.": "error"})
    fallback = make_fake_voice("inworld")
    log = traffic.ProviderLog()
    router = traffic.FailoverVoice([primary, fallback], ["cartesia", "inworld"], log=log)
    sink = make_sink()
    began = time.monotonic()
    asyncio.run(run_router(router, sink, [_frames().LLMTextFrame("Hello there.")]))
    assert time.monotonic() - began < 1.0
    assert fallback.sentences == ["Hello there."] and audio_count(sink) == 1
    assert not any(isinstance(f, _frames().ErrorFrame) for f in sink.frames)
    assert log.fallbacks[0]["reason"] == "failed with RuntimeError"
    assert log.fallbacks[0]["at_ms"] < 500


def test_a_third_provider_in_the_chain_takes_over_when_the_second_stalls_too():
    first = make_fake_voice("cartesia", modes={"Hi.": "stall"})
    second = make_fake_voice("inworld", modes={"Hi.": "stall"})
    third = make_fake_voice("elevenlabs")
    log = traffic.ProviderLog()
    router = traffic.FailoverVoice([first, second, third], ["cartesia", "inworld", "elevenlabs"],
                                   log=log, wait_s=0.05)
    sink = make_sink()
    asyncio.run(run_router(router, sink, [_frames().LLMTextFrame("Hi.")]))
    assert router.active_provider == "elevenlabs" and third.sentences == ["Hi."]
    assert [(f["from"], f["to"]) for f in log.fallbacks] == [("cartesia", "inworld"),
                                                            ("inworld", "elevenlabs")]
    assert log.served_by()["voice"] == "elevenlabs" and audio_count(sink) == 1


def test_when_the_whole_chain_stalls_the_failure_is_logged_and_nothing_is_invented():
    only = make_fake_voice("cartesia", modes={"Hi.": "stall"})
    log = traffic.ProviderLog()
    router = traffic.FailoverVoice([only], ["cartesia"], log=log, wait_s=0.05)
    sink = make_sink()
    asyncio.run(run_router(router, sink, [_frames().LLMTextFrame("Hi.")]))
    assert audio_count(sink) == 0
    assert log.fallbacks == [] and log.failures[0]["piece"] == "voice"
    assert log.failures[0]["provider"] == "cartesia"


def test_an_interruption_clears_the_unsounded_text_so_no_fallback_fires():
    primary = make_fake_voice("cartesia", modes={"Never mind.": "stall"})
    fallback = make_fake_voice("inworld")
    log = traffic.ProviderLog()
    router = traffic.FailoverVoice([primary, fallback], ["cartesia", "inworld"], log=log,
                                   wait_s=0.2)
    sink = make_sink()
    frames = _frames()
    # (the interruption follows the text: a system frame queued with no gap would overtake it)
    asyncio.run(run_router(router, sink, [frames.LLMTextFrame("Never mind."),
                                          (0.05, frames.InterruptionFrame())]))
    assert fallback.sentences == [] and log.fallbacks == []
    assert primary.interrupted == 1


def test_make_tts_builds_the_voice_chain_into_a_failover_voice(monkeypatch):
    monkeypatch.setenv("TTS_PROVIDER", "cartesia")
    monkeypatch.setenv("TRAFFIC_VOICE_FALLBACK", "inworld")
    monkeypatch.setenv(providers.CARTESIA_KEY_NAME, "not-a-real-key")
    monkeypatch.setenv("CARTESIA_VOICE_ID", "fake-voice-id")
    monkeypatch.setenv(providers.INWORLD_KEY_NAME, "not-a-real-key")
    monkeypatch.setenv("INWORLD_VOICE", "ExampleVoice")
    seen = []
    plan = traffic.plan_for("resident-01", now=NOW)
    voice = providers.make_tts(default_cls=object, voice="af_heart",
                               provider=plan.providers["voice"], chain=plan.chains["voice"],
                               switches=plan.switches, log=plan.log,
                               wait_s=plan.wait_ms / 1000,
                               on_served=lambda piece, name: seen.append((piece, name)))
    assert type(voice).__name__ == "_FailoverVoice"
    assert voice.active_provider == "cartesia"
    assert voice._names == ["cartesia", "inworld"]
    assert seen == [("voice", "cartesia")]
    # a fallback that fails to build is skipped, the primary still serves alone
    def down(rate, switches=None):
        raise RuntimeError("provider down")

    monkeypatch.setattr(providers, "_inworld_tts", down)
    monkeypatch.setitem(providers._fallback, "tts", False)
    alone = providers.make_tts(default_cls=object, voice="af_heart", provider="cartesia",
                               chain=["cartesia", "inworld"], switches=plan.switches,
                               log=plan.log)
    assert type(alone).__name__ == "CartesiaTTSService"
    # a fallback whose settings are missing is refused naming the setting, never hidden
    monkeypatch.undo()
    monkeypatch.setenv("TTS_PROVIDER", "cartesia")
    monkeypatch.setenv(providers.CARTESIA_KEY_NAME, "not-a-real-key")
    monkeypatch.setenv("CARTESIA_VOICE_ID", "fake-voice-id")
    monkeypatch.setenv("INWORLD_VOICE", "ExampleVoice")
    with pytest.raises(ValueError, match=providers.INWORLD_KEY_NAME):
        providers.make_tts(default_cls=object, voice="af_heart", provider="cartesia",
                           chain=["cartesia", "inworld"], switches=plan.switches,
                           log=plan.log)


# ---------- 4. per-call switches: default, then dial, then test override ----------

def test_switch_defaults_are_todays_settings(monkeypatch):
    plan = traffic.plan_for("resident-01", now=NOW)
    assert plan.switches == {"breaths": False, "tags": False, "filler_words": True}
    monkeypatch.setenv("TTS_BREATHS_ENABLED", "on")
    monkeypatch.setenv("TTS_TAGS_ENABLED", "on")
    monkeypatch.setenv("DEEPGRAM_FILLER_WORDS", "false")
    plan = traffic.plan_for("resident-01", now=NOW)
    assert plan.switches == {"breaths": True, "tags": True, "filler_words": False}
    assert set(plan.switch_source.values()) == {"default"}


def test_a_switch_dial_assigns_stickily_and_an_override_beats_it(monkeypatch):
    monkeypatch.setenv("TRAFFIC_SWITCH_BREATHS", "on=50, off=50")
    monkeypatch.setenv("TRAFFIC_SWITCH_TAGS", "on=50, off=50")
    monkeypatch.setenv("TTS_BREATHS_ENABLED", "off")
    plans = [traffic.plan_for(r, now=NOW) for r in TEN_RESIDENTS]
    tags = [p.switches["tags"] for p in plans]
    assert tags.count(True) == 5 and tags.count(False) == 5  # split as set (seed 1234)
    assert all(p.switch_source["tags"] == "dial" for p in plans)
    assert all(p.switch_source["breaths"] == "dial" for p in plans)
    assert plans[0].switches["tags"] == traffic.plan_for("resident-01", now=NOW).switches["tags"]
    # the test override is the top layer
    override = traffic.plan_for("resident-01", now=NOW, overrides={"tags": False,
                                                                   "breaths": "on"})
    assert override.switches["tags"] is False and override.switches["breaths"] is True
    assert override.switch_source["tags"] == "override"
    assert override.switch_source["breaths"] == "override"
    assert override.switch_source["filler_words"] == "default"


def test_two_calls_at_once_with_different_switches_each_get_their_own(monkeypatch):
    # Two calls in the same process, both speaking through Inworld, one with breaths on and
    # one with tags on: each call's speech step is bound to its own plan.
    monkeypatch.setenv("INWORLD_VOICE", "ExampleVoice")
    monkeypatch.setenv(providers.INWORLD_KEY_NAME, "not-a-real-key")
    monkeypatch.setenv("TTS_PROVIDER", "inworld")
    plan_a = traffic.plan_for("resident-01", now=NOW,
                              overrides={"breaths": True, "tags": False, "filler_words": True})
    plan_b = traffic.plan_for("resident-02", now=NOW,
                              overrides={"breaths": False, "tags": True, "filler_words": False})
    voice_a = providers.make_tts(default_cls=object, voice="af_heart",
                                 provider=plan_a.providers["voice"], chain=plan_a.chains["voice"],
                                 switches=plan_a.switches, log=plan_a.log)
    voice_b = providers.make_tts(default_cls=object, voice="af_heart",
                                 provider=plan_b.providers["voice"], chain=plan_b.chains["voice"],
                                 switches=plan_b.switches, log=plan_b.log)
    transform_a = [fn for kind, fn in voice_a._text_transforms if kind == "*"][0]
    transform_b = [fn for kind, fn in voice_b._text_transforms if kind == "*"][0]
    reply = ("I remember the long walk by the river last summer with the whole family together "
             "[sigh] and it was a good day.")

    async def both():
        return await asyncio.gather(transform_a(reply, "sentence"),
                                    transform_b(reply, "sentence"))

    out_a, out_b = asyncio.run(both())
    assert "[takes a breath in]" in out_a and "[takes a breath in]" not in out_b  # breaths on for A only
    assert "[sigh]" in out_b  # tags on for B: the brain's neutral tag is translated
    # (with breaths on the breath step translates the chunk's tags too, the documented rule)
    assert "[sigh]" in out_a
    # and each one on its own still gives the same answer (no shared state between calls)
    assert asyncio.run(transform_a(reply, "sentence")) == out_a
    assert asyncio.run(transform_b(reply, "sentence")) == out_b
    # a third call at the same time with both switches off gets the reply unchanged
    plan_c = traffic.plan_for("resident-03", now=NOW,
                              overrides={"breaths": False, "tags": False})
    voice_c = providers.make_tts(default_cls=object, voice="af_heart", provider="inworld",
                                 chain=["inworld"], switches=plan_c.switches, log=plan_c.log)
    transform_c = [fn for kind, fn in voice_c._text_transforms if kind == "*"][0]
    assert asyncio.run(transform_c(reply, "sentence")) == reply


def test_a_breaths_switch_alone_never_turns_tags_on_and_off_changes_nothing(monkeypatch):
    monkeypatch.setenv("TTS_PROVIDER", "inworld")
    monkeypatch.setenv("INWORLD_VOICE", "ExampleVoice")
    monkeypatch.setenv(providers.INWORLD_KEY_NAME, "not-a-real-key")
    reply = "That sounds like a long day [sigh] and I am glad you called me today."
    on = providers.make_tts(default_cls=object, voice="af_heart", provider="inworld",
                            chain=["inworld"], switches={"breaths": True, "tags": False})
    off = providers.make_tts(default_cls=object, voice="af_heart", provider="inworld",
                             chain=["inworld"], switches={"breaths": False, "tags": False})
    transform_on = [fn for kind, fn in on._text_transforms if kind == "*"][0]
    transform_off = [fn for kind, fn in off._text_transforms if kind == "*"][0]
    out_on = asyncio.run(transform_on(reply, "sentence"))
    assert "[takes a breath in]" in out_on
    assert asyncio.run(transform_off(reply, "sentence")) == reply  # both off: unchanged


def test_the_brain_hears_about_tags_only_for_a_call_with_tags_on_and_a_voice_that_has_them(
        monkeypatch):
    monkeypatch.setenv("INWORLD_VOICE", "ExampleVoice")
    monkeypatch.setenv(providers.INWORLD_KEY_NAME, "not-a-real-key")
    from voice import tags
    on = traffic.plan_for("resident-01", now=NOW,
                          overrides={"voice": "inworld", "tags": True})
    off = traffic.plan_for("resident-01", now=NOW,
                           overrides={"voice": "inworld", "tags": False})
    block_on = tags.prompt_block(table=tags.active_table(on.providers["voice"]),
                                 enabled=on.switches["tags"])
    block_off = tags.prompt_block(table=tags.active_table(off.providers["voice"]),
                                  enabled=off.switches["tags"])
    assert block_on.startswith("Spoken tags:") and "[sigh]" in block_on
    assert block_off == ""
    # tags on but the dial's voice (Kokoro) has no tags at all: still no block
    kokoro = traffic.plan_for("resident-01", now=NOW,
                              overrides={"voice": "kokoro", "tags": True})
    assert tags.prompt_block(table=tags.active_table(kokoro.providers["voice"]),
                             enabled=kokoro.switches["tags"]) == ""


def test_filler_words_ride_on_each_calls_own_connection(monkeypatch):
    monkeypatch.setenv("TTS_PROVIDER", "kokoro")
    plan_on = traffic.plan_for("resident-01", now=NOW, overrides={"filler_words": True})
    plan_off = traffic.plan_for("resident-02", now=NOW, overrides={"filler_words": False})
    from pipecat.services.deepgram.stt import DeepgramSTTService
    from voice import stt
    key = stt.DEEPGRAM_KEY_NAME
    monkeypatch.setenv(key, "not-a-real-key")
    stt_on = providers.make_stt(default_cls=pipeline.Deepgram, settings_cls=DeepgramSTTService.Settings,
                                key_name=key, provider=plan_on.providers["listening"],
                                chain=plan_on.chains["listening"],
                                filler_words="true" if plan_on.switches["filler_words"] else "false")
    stt_off = providers.make_stt(default_cls=pipeline.Deepgram, settings_cls=DeepgramSTTService.Settings,
                                 key_name=key, provider=plan_off.providers["listening"],
                                 chain=plan_off.chains["listening"],
                                 filler_words="true" if plan_off.switches["filler_words"] else "false")
    assert stt_on._build_connect_kwargs()["request_options"]["additional_query_parameters"] == {
        "filler_words": "true"}
    assert stt_off._build_connect_kwargs()["request_options"]["additional_query_parameters"] == {
        "filler_words": "false"}


def test_build_carries_the_plan_into_the_call_and_defaults_to_todays_wiring(monkeypatch):
    built = pipeline._build(None, "stt_key_name", "brain_key_name")
    plan = built[2]._traffic
    assert plan.providers == {"listening": "deepgram", "brain": "groq", "voice": "kokoro"}
    assert plan.switches == {"breaths": False, "tags": False, "filler_words": True}
    assert plan.chains == {"listening": ["deepgram"], "brain": ["groq"], "voice": ["kokoro"]}
    built = pipeline._build(None, "stt_key_name", "brain_key_name",
                            traffic={"breaths": True, "filler_words": False},
                            resident_id="resident-01")
    plan = built[2]._traffic
    assert plan.resident_id == "resident-01"
    assert plan.switches["breaths"] is True and plan.switch_source["breaths"] == "override"
    assert plan.switches["filler_words"] is False
    assert plan.log.switches == plan.switches


def test_call_log_keeps_its_traffic_attribute_default_none():
    assert pipeline.CallLog().traffic is None
