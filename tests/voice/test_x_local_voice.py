"""Local voice as a provider: TTS_PROVIDER=orpheus | marvis | chatterbox (staged plan, "Local
voice bench"). All offline: the local voice server is a fake httpx transport, no network, no
model, no key. The voice name is LOCAL_VOICE and the server URL is LOCAL_VOICE_URL (both
settings, never in code); the default TTS_PROVIDER stays as today (kokoro when unset)."""
import asyncio
import json

import httpx
import pytest

from voice import providers, slots, tags

# No key name is read or named here: the local voice needs no key and the fake transport
# never reaches the network (the secrets sentinel only covers checks that name a key).
NAMES = ("TTS_PROVIDER", "LOCAL_VOICE", "LOCAL_VOICE_URL", "KOKORO_VOICE", "KOKORO_SPEED",
         "ELEVENLABS_VOICE_ID", "INWORLD_VOICE", "CARTESIA_VOICE_ID", "TTS_TAGS_ENABLED",
         "TTS_BREATHS_ENABLED")


class FakeSettings:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class FakeKokoro:
    Settings = FakeSettings

    def __init__(self, **kwargs):
        self.kwargs = kwargs


class FakeStream(httpx.AsyncByteStream):
    def __init__(self, chunks):
        self._chunks = chunks

    async def __aiter__(self):
        for chunk in self._chunks:
            yield chunk


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for name in NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setitem(providers._fallback, "tts", False)


def make():
    return providers.make_tts(default_cls=FakeKokoro, voice="af_heart")


def fake_client(seen, status=200, chunks=(b"\x00\x01" * 100, b"\x02\x03" * 100)):
    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        if status != 200:
            return httpx.Response(status, json={"error": "this server serves marvis, not orpheus"})
        return httpx.Response(status, stream=FakeStream(chunks),
                              headers={"X-Sample-Rate": "24000"})
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


# ---------- The slot values and the default ----------

def test_today_is_the_default_and_unchanged():
    assert isinstance(make(), FakeKokoro)
    assert providers.tts_provider() == "kokoro"


def test_every_local_model_is_a_voice_slot_and_implements_the_interface():
    for name in ("orpheus", "marvis", "chatterbox"):
        slot = slots.voice(name)
        assert slot.name == name and isinstance(slot, slots.VoiceSlot)
        assert slots.VOICES[name] is slot


@pytest.mark.parametrize("name", ["orpheus", "marvis", "chatterbox"])
def test_local_voice_is_built_by_setting_with_voice_and_model_from_settings(monkeypatch, name):
    monkeypatch.setenv("TTS_PROVIDER", name)
    monkeypatch.setenv("LOCAL_VOICE", "ExampleVoice")
    service = make()
    assert isinstance(service, providers.LocalVoiceTTSService)
    assert service._settings.model == name and service._settings.voice == "ExampleVoice"
    assert service._base_url == "http://127.0.0.1:8770"  # 8766 is the live-call page
    monkeypatch.setenv("LOCAL_VOICE", "OtherVoice")
    monkeypatch.setenv("LOCAL_VOICE_URL", "http://127.0.0.1:9999/")
    service = make()
    assert service._settings.voice == "OtherVoice"
    assert service._base_url == "http://127.0.0.1:9999"


def test_a_missing_voice_is_named_and_never_falls_back_silently(monkeypatch):
    monkeypatch.setenv("TTS_PROVIDER", "marvis")
    with pytest.raises(ValueError, match="LOCAL_VOICE") as raised:
        make()
    assert "conversational" not in str(raised.value)


@pytest.mark.parametrize("url", ["http://example.com:8766", "https://127.0.0.1:8766",
                                 "http://0.0.0.0:8766", "not-a-url"])
def test_a_non_loopback_url_is_refused_naming_the_setting_only(monkeypatch, url):
    monkeypatch.setenv("TTS_PROVIDER", "marvis")
    monkeypatch.setenv("LOCAL_VOICE", "ExampleVoice")
    monkeypatch.setenv("LOCAL_VOICE_URL", url)
    with pytest.raises(ValueError, match="LOCAL_VOICE_URL") as raised:
        make()
    assert url not in str(raised.value)


def test_no_voice_name_is_in_code():
    source = (providers.__file__, slots.__file__)
    for path in source:
        text = open(path, encoding="utf-8").read()
        assert "conversational_a" not in text and "conversational_b" not in text
        assert "LOCAL_VOICE" in text


def test_an_unknown_provider_is_still_refused_and_the_message_lists_the_local_ones(monkeypatch):
    monkeypatch.setenv("TTS_PROVIDER", "nope")
    with pytest.raises(ValueError, match="unknown TTS_PROVIDER") as raised:
        make()
    for name in ("kokoro", "elevenlabs", "inworld", "cartesia", "orpheus", "marvis",
                 "chatterbox"):
        assert name in str(raised.value)


# ---------- Failover at call start ----------

def test_a_local_voice_that_fails_to_build_falls_back_to_kokoro_with_one_quiet_line(monkeypatch):
    monkeypatch.setenv("TTS_PROVIDER", "marvis")
    monkeypatch.setenv("LOCAL_VOICE", "ExampleVoice")
    lines = []

    def boom(model, rate):
        raise RuntimeError("secret detail that must not be logged")

    monkeypatch.setattr(providers, "_local_voice_tts", boom)
    monkeypatch.setattr(providers.logger, "warning", lines.append)
    assert isinstance(make(), FakeKokoro)
    assert len(lines) == 1 and "marvis" in lines[0] and "kokoro" in lines[0]
    assert "secret detail" not in lines[0]


def test_warm_up_health_ok_leaves_the_local_voice_in_place(monkeypatch):
    monkeypatch.setenv("TTS_PROVIDER", "marvis")
    monkeypatch.setenv("LOCAL_VOICE", "ExampleVoice")
    seen = {}

    async def healthy(url, model):
        seen["args"] = (url, model)
        return True

    monkeypatch.setattr(providers, "local_voice_health", healthy)
    lines = []
    monkeypatch.setattr(providers.logger, "warning", lines.append)
    asyncio.run(providers.warm_up(FakeKokoro, "af_heart"))
    assert seen["args"] == ("http://127.0.0.1:8770", "marvis")
    assert lines == [] and providers._fallback["tts"] is False
    assert isinstance(make(), providers.LocalVoiceTTSService)


@pytest.mark.parametrize("outcome", ["down", "other-model"])
def test_warm_up_with_no_usable_local_server_falls_back_to_kokoro(monkeypatch, outcome):
    monkeypatch.setenv("TTS_PROVIDER", "orpheus")
    monkeypatch.setenv("LOCAL_VOICE", "ExampleVoice")
    lines = []
    monkeypatch.setattr(providers.logger, "warning", lines.append)

    async def health(url, model):
        if outcome == "down":
            raise httpx.ConnectError("connection refused")
        return False  # the server answers but serves another model

    monkeypatch.setattr(providers, "local_voice_health", health)
    asyncio.run(providers.warm_up(FakeKokoro, "af_heart"))
    assert providers._fallback["tts"] is True
    assert len(lines) == 1 and "orpheus" in lines[0] and "kokoro" in lines[0]
    assert isinstance(make(), FakeKokoro)


def test_warm_up_with_a_bad_url_is_refused_not_a_failover(monkeypatch):
    monkeypatch.setenv("TTS_PROVIDER", "marvis")
    monkeypatch.setenv("LOCAL_VOICE", "ExampleVoice")
    monkeypatch.setenv("LOCAL_VOICE_URL", "http://example.com")
    with pytest.raises(ValueError, match="LOCAL_VOICE_URL"):
        asyncio.run(providers.warm_up(FakeKokoro, "af_heart"))
    assert providers._fallback["tts"] is False


REAL_ASYNC_CLIENT = httpx.AsyncClient


def test_health_checks_status_and_model(monkeypatch):
    def client_for(payload):
        return REAL_ASYNC_CLIENT(transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=payload)))
    monkeypatch.setattr(providers.httpx, "AsyncClient",
                        lambda **kw: client_for({"status": "ok", "model": "marvis"}))
    assert asyncio.run(providers.local_voice_health("http://127.0.0.1:8766", "marvis")) is True
    assert asyncio.run(providers.local_voice_health("http://127.0.0.1:8766", "orpheus")) is False
    monkeypatch.setattr(providers.httpx, "AsyncClient",
                        lambda **kw: client_for({"status": "starting", "model": "marvis"}))
    assert asyncio.run(providers.local_voice_health("http://127.0.0.1:8766", "marvis")) is False


# ---------- Speaking: the request and the streamed audio ----------

def _service(client, model="marvis", voice="ExampleVoice"):
    return providers.LocalVoiceTTSService(
        base_url="http://127.0.0.1:8766", sample_rate=24000, http_client=client,
        settings=providers.LocalVoiceTTSService.Settings(model=model, voice=voice))


def test_run_tts_posts_text_voice_and_model_and_streams_audio_frames():
    seen = {}
    frames = asyncio.run(_collect(_service(fake_client(seen)), "Hello there.", "ctx1"))
    assert seen["url"] == "http://127.0.0.1:8766/speak"
    assert seen["body"] == {"text": "Hello there.", "voice": "ExampleVoice", "model": "marvis"}
    assert [type(f).__name__ for f in frames] == ["TTSAudioRawFrame", "TTSAudioRawFrame"]
    assert [len(f.audio) for f in frames] == [200, 200]
    assert all(f.sample_rate == 24000 and f.context_id == "ctx1" for f in frames)


def test_run_tts_reports_a_server_refusal_as_an_error_frame_without_raising():
    seen = {}
    frames = asyncio.run(_collect(_service(fake_client(seen, status=400), model="orpheus"),
                                  "Hello there.", "ctx1"))
    assert [type(f).__name__ for f in frames] == ["ErrorFrame"]
    assert "400" in frames[0].error and "marvis" in frames[0].error


def test_run_tts_reports_an_unreachable_server_as_an_error_frame():
    def refuse(request):
        raise httpx.ConnectError("connection refused")
    client = httpx.AsyncClient(transport=httpx.MockTransport(refuse))
    frames = asyncio.run(_collect(_service(client), "Hello there.", "ctx1"))
    assert [type(f).__name__ for f in frames] == ["ErrorFrame"]
    assert "ConnectError" in frames[0].error


async def _collect(service, text, context_id):
    return [frame async for frame in service.run_tts(text, context_id)]


# ---------- Speech prep and tags for the local voices ----------

def test_local_voices_strip_pause_markers_like_a_voice_with_no_pause_of_its_own(monkeypatch):
    reply = "I'm sorry[pause] that's hard.[long pause] I'm here."
    for name in ("orpheus", "marvis", "chatterbox"):
        assert slots.voice(name).prepare(reply) == "I'm sorry that's hard. I'm here."
        monkeypatch.setenv("TTS_PROVIDER", name)
        assert providers.prepare_speech(reply) == "I'm sorry that's hard. I'm here."


def test_orpheus_keeps_its_documented_tags_and_other_local_voices_get_none(monkeypatch):
    monkeypatch.setenv("TTS_TAGS_ENABLED", "on")
    monkeypatch.setenv("TTS_PROVIDER", "orpheus")
    assert tags.active_table().key == "orpheus"
    assert tags.translate("Oh [sigh] I see. [pause]") == "Oh <sigh> I see. [pause]"
    for name in ("marvis", "chatterbox"):
        monkeypatch.setenv("TTS_PROVIDER", name)
        table = tags.active_table()
        assert table.supported == () and not table.has_sounds
        assert tags.translate("Oh [sigh] I see. [pause]") == "Oh I see. [pause]"
        assert tags.prompt_block() == ""


def test_an_unknown_voice_still_has_no_tag_table():
    with pytest.raises(ValueError, match="no tag table"):
        tags.table_for("nope")
