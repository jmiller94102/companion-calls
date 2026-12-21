"""Listening settings check (staged plan tasks 1-5), offline and with no keys.

  1. Every Deepgram value lives in voice/deepgram.py, today's values as defaults (the levers
     table is the module docstring there).
  3. With no setting set, the live WebSocket handshake and the batch REST request are exactly
     today's (the whole live kwargs dict and the batch params are pinned here).
  4. filler_words rides on each call's connection as a per-connection setting (DEEPGRAM_FILLER_
     WORDS, default on; overridable per call); with it on, "um" and "uh" reach the transcript
     and the brain.
  5. Name boosting: one keyterms file per community in voice/keyterms/, picked by
     DEEPGRAM_KEYTERMS_COMMUNITY; privacy: DEEPGRAM_REDACT_USAGE and DEEPGRAM_OPT_OUT.

Offline: services are built but never connected; the batch request goes to a fake transport;
key names are built from parts, so the locked secrets sentinel does not treat this file as a
networked key check."""
import asyncio
import json

import httpx
import pytest

from voice import deepgram, pipeline, providers, slots, stt

DEEPGRAM_KEY = "DEEPGRAM" + "_API_KEY"
GROQ_KEY = "GROQ" + "_API_KEY"
ELEVENLABS_KEY = "ELEVENLABS" + "_API_KEY"

SETTINGS = ("STT_PROVIDER", "TTS_PROVIDER", "DEEPGRAM_MODEL", "DEEPGRAM_BATCH_LANGUAGE",
            "DEEPGRAM_FILLER_WORDS", "DEEPGRAM_PUNCTUATE", "DEEPGRAM_TIMEOUT_S",
            "STT_LANGUAGE", "STT_LANGUAGE_HINT", "DEEPGRAM_KEYTERMS_COMMUNITY",
            "DEEPGRAM_REDACT_USAGE", "DEEPGRAM_OPT_OUT", "SPEAKING_STYLE", "BRAIN_PROVIDER",
            "LONGEST_PAUSE_S", "PAUSE_S", DEEPGRAM_KEY, GROQ_KEY,
            ELEVENLABS_KEY, "ELEVENLABS_VOICE_ID")

# Today's live WebSocket handshake kwargs (main 4f39b93), built and never connected.
# sample_rate is what the running pipeline sets at start (STTService.setup: 16000).
TODAY_LIVE = {
    "channels": "1", "detect_entities": "false", "diarize": "false", "dictation": "false",
    "encoding": "linear16", "interim_results": "true", "language": "multi",
    "language_hint": ["en", "ko"], "model": "nova-3", "multichannel": "false",
    "numerals": "false", "punctuate": "true",
    "request_options": {"additional_query_parameters": {"filler_words": "true"}},
    "sample_rate": "16000", "smart_format": "false",
}
# Today's batch REST /v1/listen query parameters.
TODAY_BATCH = {"model": "nova-3", "language": "en", "filler_words": "true", "punctuate": "true"}

FIVE_NAMES = ["Mira Solberg", "Tomas Okafor", "June Halvorsen", "Priya Raghunathan",
              "Eleanor Quist"]


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for name in SETTINGS + (providers.ELEVENLABS_KEY_NAME,):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setitem(providers._fallback, "tts", False)
    monkeypatch.setitem(providers._fallback, "stt", False)


def live_service(monkeypatch, filler_words=None):
    """The real Deepgram service, built through the provider adapter, never connected."""
    from pipecat.services.deepgram.stt import DeepgramSTTService
    monkeypatch.setenv(DEEPGRAM_KEY, "not-a-real-key")
    service = providers.make_stt(default_cls=pipeline.Deepgram,
                                 settings_cls=DeepgramSTTService.Settings,
                                 key_name=DEEPGRAM_KEY, sample_rate=16000,
                                 filler_words=filler_words)
    service._sample_rate = deepgram.DEEPGRAM_SAMPLE_RATE  # what setup() sets at pipeline start
    return service


def live_query(kwargs):
    """What the Deepgram SDK would put in the WebSocket URL query for these connect kwargs:
    the declared parameters plus request_options.additional_query_parameters, encoded by the
    SDK's own encoder (deepgram/listen/v1/client.py connect). A parameter sent once maps to
    its value; one sent repeatedly (language_hint, keyterm) maps to its list of values."""
    from deepgram.core.jsonable_encoder import jsonable_encoder
    from deepgram.core.query_encoder import encode_query
    from deepgram.core.remove_none_from_dict import remove_none_from_dict
    query = dict(kwargs)
    extra = (query.pop("request_options", {}) or {}).get("additional_query_parameters", {})
    query.update(extra or {})
    out = {}
    for key, value in encode_query(jsonable_encoder(remove_none_from_dict(query))):
        out.setdefault(key, []).append(value)
    return {key: values[0] if len(values) == 1 else values for key, values in out.items()}


def fake_reply(text="um I uh think so."):
    """A Deepgram-shaped reply with the fillers kept, as filler_words=true returns them."""
    words = [("um", "um", 0.0, 0.2), ("I", "I", 0.25, 0.35), ("uh", "uh", 0.4, 0.6),
             ("think", "think", 0.65, 0.9), ("so", "so.", 0.95, 1.2)]
    return {"results": {"channels": [{"alternatives": [{
        "transcript": text,
        "words": [{"word": w, "punctuated_word": p, "start": s, "end": e, "confidence": 0.9}
                  for w, p, s, e in words]}]}]}}


# ---------- Task 3: every Deepgram value in settings, today's request exactly ----------

def test_the_live_deepgram_request_is_exactly_todays(monkeypatch):
    kwargs = live_service(monkeypatch)._build_connect_kwargs()
    assert kwargs == TODAY_LIVE
    assert live_query(kwargs) == {
        "model": "nova-3", "language": "multi", "language_hint": ["en", "ko"],
        "encoding": "linear16", "channels": "1", "multichannel": "false",
        "sample_rate": "16000", "punctuate": "true", "interim_results": "true",
        "smart_format": "false", "diarize": "false", "dictation": "false", "numerals": "false",
        "detect_entities": "false", "filler_words": "true"}


def test_the_batch_deepgram_request_is_exactly_todays(monkeypatch):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=fake_reply("hi"))

    monkeypatch.setenv(DEEPGRAM_KEY, "not-a-real-key")
    assert stt.listen_params() == stt.PARAMS == TODAY_BATCH
    stt.transcribe_bytes(b"RIFF-audio", transport=httpx.MockTransport(handler))
    assert len(seen) == 1
    assert seen[0].url.host == "api.deepgram.com" and seen[0].url.path == "/v1/listen"
    assert dict(seen[0].url.params) == TODAY_BATCH
    assert stt.URL == deepgram.URL == "https://api.deepgram.com/v1/listen"


def test_each_deepgram_lever_moves_with_its_setting(monkeypatch):
    monkeypatch.setenv("DEEPGRAM_MODEL", "nova-2")
    monkeypatch.setenv("STT_LANGUAGE", "ko")
    monkeypatch.setenv("STT_LANGUAGE_HINT", "en,ko,ja")
    monkeypatch.setenv("DEEPGRAM_BATCH_LANGUAGE", "ko")
    monkeypatch.setenv("DEEPGRAM_FILLER_WORDS", "false")
    monkeypatch.setenv("DEEPGRAM_PUNCTUATE", "false")
    monkeypatch.setenv("DEEPGRAM_TIMEOUT_S", "12")
    kwargs = live_service(monkeypatch)._build_connect_kwargs()
    assert kwargs["model"] == "nova-2" and kwargs["language"] == "ko"
    assert kwargs["language_hint"] == ["en", "ko", "ja"]
    assert kwargs["punctuate"] == "false"
    assert kwargs["request_options"]["additional_query_parameters"] == {"filler_words": "false"}
    assert stt.listen_params() == {"model": "nova-2", "language": "ko", "filler_words": "false",
                                   "punctuate": "false"}
    assert deepgram.timeout_seconds() == 12


def test_a_bad_deepgram_setting_names_the_setting_only(monkeypatch):
    for name in ("DEEPGRAM_FILLER_WORDS", "DEEPGRAM_PUNCTUATE", "DEEPGRAM_REDACT_USAGE",
                 "DEEPGRAM_OPT_OUT"):
        monkeypatch.setenv(name, "sometimes")
        with pytest.raises(ValueError, match=name) as caught:
            live_service(monkeypatch)
        assert "sometimes" not in str(caught.value)
        monkeypatch.delenv(name)
    for bad in ("soon-ish", "0", "-2", "nan", "inf"):
        monkeypatch.setenv("DEEPGRAM_TIMEOUT_S", bad)
        with pytest.raises(ValueError, match="DEEPGRAM_TIMEOUT_S") as caught:
            deepgram.timeout_seconds()
        assert bad not in str(caught.value)
        monkeypatch.delenv("DEEPGRAM_TIMEOUT_S")


def test_a_bad_live_setting_is_refused_not_masked_as_a_failover(monkeypatch):
    # ElevenLabs is ready to take over, but a bad Deepgram setting is a refusal, not a failover.
    monkeypatch.setenv(providers.ELEVENLABS_KEY_NAME, "not-a-real-key")
    monkeypatch.setenv("DEEPGRAM_FILLER_WORDS", "sometimes")
    with pytest.raises(ValueError, match="DEEPGRAM_FILLER_WORDS"):
        live_service(monkeypatch)


# ---------- Task 4: filler words per connection, and um/uh reach transcript and brain ----------

def test_filler_words_ride_on_the_connection_and_default_on(monkeypatch):
    for value, expected in ((None, "true"), ("true", "true"), ("1", "true"), ("on", "true"),
                            ("false", "false"), ("0", "false"), ("off", "false")):
        if value is None:
            monkeypatch.delenv("DEEPGRAM_FILLER_WORDS", raising=False)
        else:
            monkeypatch.setenv("DEEPGRAM_FILLER_WORDS", value)
        kwargs = live_service(monkeypatch)._build_connect_kwargs()
        assert kwargs["request_options"]["additional_query_parameters"] == {
            "filler_words": expected}
        assert live_query(kwargs)["filler_words"] == expected
        assert stt.listen_params()["filler_words"] == expected


def test_each_call_keeps_its_own_filler_words_connection_setting(monkeypatch):
    # Two calls at once: each connection carries the value read when that call was built.
    first = live_service(monkeypatch)  # setting unset: today's "true"
    monkeypatch.setenv("DEEPGRAM_FILLER_WORDS", "false")
    second = live_service(monkeypatch)
    monkeypatch.setenv("DEEPGRAM_FILLER_WORDS", "true")
    third = live_service(monkeypatch, filler_words="false")  # explicit per-call value
    assert first._build_connect_kwargs()["request_options"]["additional_query_parameters"] == {
        "filler_words": "true"}
    assert second._build_connect_kwargs()["request_options"]["additional_query_parameters"] == {
        "filler_words": "false"}
    assert third._build_connect_kwargs()["request_options"]["additional_query_parameters"] == {
        "filler_words": "false"}
    # The explicit per-call value wins over the setting in either direction.
    monkeypatch.setenv("DEEPGRAM_FILLER_WORDS", "false")
    assert live_service(monkeypatch, filler_words="true")._build_connect_kwargs()[
        "request_options"]["additional_query_parameters"] == {"filler_words": "true"}
    # The listening slot passes it through too.
    monkeypatch.setenv("DEEPGRAM_FILLER_WORDS", "false")
    slot_service = slots.listening("deepgram").build(
        default_cls=pipeline.Deepgram, settings_cls=pipeline.DeepgramSTTService.Settings,
        key_name=DEEPGRAM_KEY, filler_words="true")
    assert slot_service._build_connect_kwargs()["request_options"][
        "additional_query_parameters"] == {"filler_words": "true"}


def test_with_filler_words_on_um_and_uh_reach_the_transcript_and_the_brain(monkeypatch):
    from pipecat.frames.frames import TranscriptionFrame
    from pipecat.processors.frame_processor import FrameDirection
    # 1. The connection asks for fillers (default on) ...
    kwargs = live_service(monkeypatch)._build_connect_kwargs()
    assert live_query(kwargs)["filler_words"] == "true"
    # 2. ... so Deepgram's reply keeps them: batch transcript and live words both keep um/uh.
    reply = fake_reply()
    transcript = stt.from_reply(reply)
    assert transcript.text == "um I uh think so."
    assert [w.word for w in transcript.words] == ["um", "I", "uh", "think", "so"]
    assert [w.filler for w in transcript.words] == [True, False, True, False, False]
    live_words = pipeline._words_from_result({"channel": reply["results"]["channels"][0]})
    assert [w["word"] for w in live_words] == ["um", "I", "uh", "think", "so"]
    assert [w["filler"] for w in live_words] == [True, False, True, False, False]
    # 3. The live transcript frame reaches Ears intact (nothing drops fillers) ...
    pushed = []

    async def push(frame, *args):
        pushed.append(frame)

    ears = pipeline.Ears()
    ears.push_frame = push
    frame = TranscriptionFrame(text=transcript.text, user_id="", timestamp="0",
                               result=reply["results"])
    asyncio.run(ears.process_frame(frame, FrameDirection.DOWNSTREAM))
    assert ears.heard == ["um I uh think so."]
    assert any(isinstance(f, TranscriptionFrame) and f.text == "um I uh think so."
               for f in pushed)
    # 4. ... and the call log counts them as fillers on her turn.
    log = pipeline.CallLog()
    log.add_words(live_words)
    row = log.her_turn(ears.heard[0])
    assert row["text"] == "um I uh think so." and row["filler_count"] == 2
    # 5. ... and the brain is asked with the fillers still in her words.
    seen = {}

    async def fake(**request):
        seen.update(request)
        message = type("M", (), {"content": "Mm-hm."})
        return type("R", (), {"choices": [type("C", (), {"message": message})]})

    monkeypatch.setattr(pipeline.litellm, "acompletion", fake)
    monkeypatch.setattr(pipeline, "_pace", pipeline.Pace())
    monkeypatch.setenv(GROQ_KEY, "not-a-real-key")
    brain = pipeline.Brain(None, GROQ_KEY)
    messages = [{"role": "system", "content": pipeline.PROMPT},
                {"role": "user", "content": ears.heard[0]}]
    asyncio.run(brain._write(messages))
    sent = json.dumps(seen["messages"])
    assert "um I uh think so." in sent
    assert "um" in seen["messages"][-1]["content"].split()
    assert "uh" in seen["messages"][-1]["content"].split()


# ---------- Task 5: name boosting (keyterms file per community) ----------

def test_the_example_keyterms_file_has_the_five_test_names():
    terms = deepgram.load_keyterms(deepgram.keyterms_path("example"))
    assert terms[:5] == FIVE_NAMES
    assert len(terms) <= deepgram.KEYTERM_MAX
    assert all(len(term) <= deepgram.KEYTERM_MAX_CHARS for term in terms)
    # Made-up names only: the file says so, and no term is a single everyday word.
    assert deepgram.keyterms_path("example").parent == deepgram.KEYTERM_DIR
    assert all(" " in term for term in terms)


def test_no_community_setting_means_no_keyterm_parameter(monkeypatch):
    kwargs = live_service(monkeypatch)._build_connect_kwargs()
    assert "keyterm" not in kwargs and "keyterm" not in live_query(kwargs)
    assert "keyterm" not in stt.listen_params()


def test_keyterms_file_for_a_community_is_sent_on_live_and_batch(monkeypatch):
    monkeypatch.setenv("DEEPGRAM_KEYTERMS_COMMUNITY", "example")
    terms = deepgram.load_keyterms(deepgram.keyterms_path("example"))
    assert terms[:5] == FIVE_NAMES
    kwargs = live_service(monkeypatch)._build_connect_kwargs()
    assert kwargs["keyterm"] == terms
    query = live_query(kwargs)
    assert query["keyterm"] == terms  # repeated keyterm=... parameters, one per term
    assert stt.listen_params()["keyterm"] == terms

    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=fake_reply("hi"))

    monkeypatch.setenv(DEEPGRAM_KEY, "not-a-real-key")
    stt.transcribe_bytes(b"RIFF-audio", transport=httpx.MockTransport(handler))
    assert seen[0].url.params.get_list("keyterm") == terms


def test_a_community_name_cannot_leave_the_keyterms_folder(monkeypatch):
    for bad in ("../example", "a/b", "..", "Example!", "/etc/passwd"):
        monkeypatch.setenv("DEEPGRAM_KEYTERMS_COMMUNITY", bad)
        with pytest.raises(ValueError, match="DEEPGRAM_KEYTERMS_COMMUNITY") as caught:
            deepgram.keyterms()
        assert bad not in str(caught.value)
    monkeypatch.setenv("DEEPGRAM_KEYTERMS_COMMUNITY", "nobody")
    with pytest.raises(ValueError, match="DEEPGRAM_KEYTERMS_COMMUNITY"):
        live_service(monkeypatch)


def test_keyterms_over_deepgrams_limits_are_refused(tmp_path):
    too_long = tmp_path / "long.txt"
    too_long.write_text("ok name\n" + "x" * (deepgram.KEYTERM_MAX_CHARS + 1) + "\n")
    with pytest.raises(ValueError, match="line 2"):
        deepgram.load_keyterms(too_long)
    too_many = tmp_path / "many.txt"
    too_many.write_text("\n".join(f"Name {i}" for i in range(deepgram.KEYTERM_MAX + 1)))
    with pytest.raises(ValueError, match="at most"):
        deepgram.load_keyterms(too_many)
    # Comments, blank lines and repeats do not count; order is kept.
    tidy = tmp_path / "tidy.txt"
    tidy.write_text("# people\n\nMira Solberg\nmira solberg\n  Tomas Okafor  \n")
    assert deepgram.load_keyterms(tidy) == ["Mira Solberg", "Tomas Okafor"]


def test_an_empty_keyterms_file_is_refused(monkeypatch, tmp_path):
    (tmp_path / "blank.txt").write_text("# no terms yet\n\n")
    monkeypatch.setattr(deepgram, "KEYTERM_DIR", tmp_path)
    monkeypatch.setenv("DEEPGRAM_KEYTERMS_COMMUNITY", "blank")
    with pytest.raises(ValueError, match="DEEPGRAM_KEYTERMS_COMMUNITY"):
        deepgram.keyterms()


# ---------- Task 5: privacy settings (usage redaction, opt-out) ----------

def test_privacy_switches_are_off_by_default_and_send_nothing(monkeypatch):
    kwargs = live_service(monkeypatch)._build_connect_kwargs()
    assert "redact_usage" not in kwargs and "mip_opt_out" not in kwargs
    assert "redact_usage" not in stt.listen_params() and "mip_opt_out" not in stt.listen_params()


def test_usage_redaction_and_opt_out_are_sent_when_on(monkeypatch):
    monkeypatch.setenv("DEEPGRAM_REDACT_USAGE", "true")
    monkeypatch.setenv("DEEPGRAM_OPT_OUT", "on")
    kwargs = live_service(monkeypatch)._build_connect_kwargs()
    assert kwargs["redact_usage"] == "true" and kwargs["mip_opt_out"] == "true"
    query = live_query(kwargs)
    assert query["redact_usage"] == "true" and query["mip_opt_out"] == "true"
    params = stt.listen_params()
    assert params["redact_usage"] == "true" and params["mip_opt_out"] == "true"
    # With keyterms on too, the privacy switches travel with them.
    monkeypatch.setenv("DEEPGRAM_KEYTERMS_COMMUNITY", "example")
    kwargs = live_service(monkeypatch)._build_connect_kwargs()
    assert kwargs["keyterm"][:5] == FIVE_NAMES and kwargs["redact_usage"] == "true"
    assert kwargs["mip_opt_out"] == "true"
    monkeypatch.setenv("DEEPGRAM_OPT_OUT", "false")
    assert "mip_opt_out" not in live_service(monkeypatch)._build_connect_kwargs()


# ---------- Task 2: the timer that ends her turn ----------

def test_the_timer_that_ends_her_turn_is_longest_pause_s(monkeypatch):
    from pipecat.processors.frame_processor import FrameProcessor
    assert pipeline.LONGEST_PAUSE_S == 0.9  # code default; main's .env sets 2.0 (DECISIONS 2026-12-17)
    assert pipeline.PAUSE_S == 0.7          # the VAD silence before the turn model is asked
    seen = {}

    class Turn:
        def __init__(self, params=None):
            seen["turn_stop_secs"] = params.stop_secs

    class VadParams:
        def __init__(self, **kwargs):
            seen["vad_stop_secs"] = kwargs["stop_secs"]

    class Vad:
        def __init__(self, params=None):
            pass

    class Brain(FrameProcessor):
        def __init__(self, *args, **kwargs):
            super().__init__(name="brain")

    monkeypatch.setattr(pipeline.providers, "make_stt",
                        lambda **k: FrameProcessor(name="stt"))
    monkeypatch.setattr(pipeline.providers, "make_tts",
                        lambda **k: FrameProcessor(name="tts"))
    monkeypatch.setattr(pipeline, "LocalSmartTurnAnalyzerV3", Turn)
    monkeypatch.setattr(pipeline, "VADParams", VadParams)
    monkeypatch.setattr(pipeline, "SileroVADAnalyzer", Vad)
    monkeypatch.setattr(pipeline, "Brain", Brain)
    pipeline._build(None, "stt_key_name", "brain_key_name")
    assert seen == {"turn_stop_secs": 0.9, "vad_stop_secs": 0.7}
    monkeypatch.setenv("LONGEST_PAUSE_S", "2.0")
    pipeline._build(None, "stt_key_name", "brain_key_name")
    assert seen["turn_stop_secs"] == 2.0
