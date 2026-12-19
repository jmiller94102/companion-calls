"""Opener pairing for the ElevenLabs voice (new check, offline, no network).

ELEVENLABS_PAIR_OPENERS=1 makes a reply's short first sentence wait for the sentence that
follows, so the two are spoken as one ElevenLabs request ("That's alright. I sat by the
window...") instead of the opener spiking on its own. These checks pin:
  - a short opener followed by a sentence goes out as ONE text send with both sentences, in
    order, on the reply's single context;
  - a reply that is only a short opener is flushed at its end, so nothing is dropped;
  - a long first sentence is sent straight away (not held);
  - with ELEVENLABS_PAIR_OPENERS unset the plain service is built and the opener is sent on
    its own (today's behaviour stays the default);
  - an interruption drops a held opener: it is never spoken into the next reply;
  - the opener rule is short and ends in . ! or , (the helper behind the hold);
  - the wording tweak: the brief tells the brain not to open with a lone acknowledgement,
    and the natural style line still fits the request cap (the locked A10 checks cover the
    cap and the required substrings; this pins the new clause)."""
import asyncio

from pipecat.frames.frames import AggregatedTextFrame, InterruptionFrame, LLMFullResponseEndFrame
from pipecat.utils.text.base_text_aggregator import TextType

from voice.providers import ELEVENLABS_KEY_NAME as ELEVENLABS_KEY  # the key's name, never its value


class FakeKokoro:
    class Settings:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    def __init__(self, **kwargs):
        self.kwargs = kwargs


class FakeWebSocket:
    def __init__(self):
        from websockets.protocol import State
        self.state = State.OPEN  # run_tts reconnects unless the socket reads as open
        self.sent = []

    async def send(self, message):
        import json
        self.sent.append(json.loads(message))


def clean_env(monkeypatch):
    for name in ("STT_PROVIDER", "TTS_PROVIDER", "ELEVENLABS_TTS_MODEL", "ELEVENLABS_VOICE_ID",
                 "ELEVENLABS_SPEED", "ELEVENLABS_STABILITY", "ELEVENLABS_SIMILARITY",
                 "ELEVENLABS_STYLE", "ELEVENLABS_CROSS_TURN", "ELEVENLABS_PAIR_OPENERS",
                 "ELEVENLABS_PAUSE_STYLE", "DEEPGRAM_MODEL", "STT_LANGUAGE",
                 "STT_LANGUAGE_HINT", ELEVENLABS_KEY):
        monkeypatch.delenv(name, raising=False)


def make(monkeypatch, **extra):
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("TTS_PROVIDER", "elevenlabs")
    monkeypatch.setenv(ELEVENLABS_KEY, "not-a-real-key")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "fakevoiceid123")
    for name, value in extra.items():
        monkeypatch.setenv(name, value)
    tts = providers.make_tts(default_cls=FakeKokoro, voice="af_heart")
    ws = FakeWebSocket()
    tts._websocket = ws
    tts._get_websocket = lambda: ws
    return tts, ws


def sentence(text):
    return AggregatedTextFrame(text, TextType.SENTENCE, raw_text=text)


def reply(tts, context_id, sentences, end=True):
    """One reply on the service: each sentence aggregates in turn, then the response ends."""
    async def run():
        tts._turn_context_id = context_id
        for text in sentences:
            await tts._handle_aggregated_text(sentence(text))
        if end:
            await tts._handle_llm_response_end(LLMFullResponseEndFrame(), None)
    asyncio.run(run())


def texts(ws):
    return [m["text"] for m in ws.sent if "context_id" in m and m.get("text") not in (None, " ")]


def inits(ws):
    return [m for m in ws.sent if m.get("text") == " " and "context_id" in m]


def test_a_short_opener_is_sent_in_the_same_chunk_as_the_next_sentence(monkeypatch):
    tts, ws = make(monkeypatch, ELEVENLABS_PAIR_OPENERS="1")
    reply(tts, "ctx1", ["That's alright.", "I sat by the window for a while this afternoon."])
    assert texts(ws) == ["That's alright. I sat by the window for a while this afternoon."]
    assert len(inits(ws)) == 1  # one context for the reply, opened by the combined send


def test_only_the_first_sentence_is_paired_and_a_comma_opener_too(monkeypatch):
    tts, ws = make(monkeypatch, ELEVENLABS_PAIR_OPENERS="1")
    reply(tts, "ctx1", ["Oh,", "I see, the tomatoes are still waiting for sun.",
                        "That's alright."])
    # the opener pairs with the second sentence; the third is a later sentence, sent as is
    assert texts(ws) == ["Oh, I see, the tomatoes are still waiting for sun.",
                         "That's alright."]


def test_a_reply_that_is_only_an_opener_is_flushed_at_its_end(monkeypatch):
    tts, ws = make(monkeypatch, ELEVENLABS_PAIR_OPENERS="1")
    reply(tts, "ctx1", ["That's alright."])
    assert texts(ws) == ["That's alright."]


def test_a_long_first_sentence_is_not_held(monkeypatch):
    tts, ws = make(monkeypatch, ELEVENLABS_PAIR_OPENERS="1")
    first = "I sat by the window for a while this afternoon."
    reply(tts, "ctx1", [first, "The sun was warm."])
    assert texts(ws) == [first, "The sun was warm."]


def test_pairing_off_keeps_todays_single_sentence_sends(monkeypatch):
    from pipecat.services.elevenlabs.tts import ElevenLabsTTSService
    tts, ws = make(monkeypatch)
    assert type(tts) is ElevenLabsTTSService
    reply(tts, "ctx1", ["That's alright.", "I sat by the window."])
    assert texts(ws) == ["That's alright.", "I sat by the window."]


def test_an_interrupted_reply_drops_its_held_opener(monkeypatch):
    tts, ws = make(monkeypatch, ELEVENLABS_PAIR_OPENERS="1")
    # the parent's interruption handler needs the pipeline's task manager (it restarts the
    # audio playback task); stub it out and pin what our subclass adds: the held opener drop.
    interrupted = []

    async def parent_interruption(self, frame, direction):
        interrupted.append(True)

    monkeypatch.setattr(type(tts).__mro__[1], "_handle_interruption", parent_interruption)

    async def run():
        tts._turn_context_id = "ctx1"
        await tts._handle_aggregated_text(sentence("Oh,"))
        assert "ctx1" in tts._held_opener
        await tts._handle_interruption(InterruptionFrame(), None)
        assert tts._held_opener == {}
        assert interrupted == [True]
        # the next reply starts clean: its opener pairs with its own second sentence
        tts._turn_context_id = "ctx2"
        await tts._handle_aggregated_text(sentence("Well,"))
        await tts._handle_aggregated_text(sentence("The garden is coming along."))
        await tts._handle_llm_response_end(LLMFullResponseEndFrame(), None)

    asyncio.run(run())
    assert texts(ws) == ["Well, The garden is coming along."]


def test_short_opener_rule(monkeypatch):
    from voice import providers
    assert providers._is_short_opener("That's alright.")
    assert providers._is_short_opener("Oh,")
    assert providers._is_short_opener("Good morning!")
    assert providers._is_short_opener("I see.")  # 2 words
    assert providers._is_short_opener("Well, that is good to hear.")  # 6 words but 29 chars
    assert not providers._is_short_opener("I sat by the window for a while this afternoon.")
    assert not providers._is_short_opener("What were you doing all that time?")  # ? is not held
    assert not providers._is_short_opener("")
    assert providers.OPENER_MAX_WORDS == 5 and providers.OPENER_MAX_CHARS == 30


def test_the_brain_is_told_not_to_open_with_a_lone_acknowledgement(monkeypatch):
    from voice import brief, style
    line = brief.OPENER.lower()
    for opener in ('"oh,"', '"mm,"', '"hmm,"', '"well,"', '"ah,"', '"i see."',
                   '"that\'s alright."'):
        assert opener in line, opener
    assert "fold it into the sentence that follows" in line
    assert len(brief.OPENER) <= 140
    assert "not alone" in style.NATURAL.lower()
    assert len(style.NATURAL) <= 160
