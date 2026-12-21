"""Tag language and translation tables: the translator, the table registry, the settings and
the brain's tag prompt block (staged plan, "Tag language and translation tables").

All offline: no network, no real key (the brain call is a fake litellm, the key name is a
made-up env name like test_a10_style.py). The tables come from bench/tag-tables/tag-tables.md
(checked 2026-12-20); every cell here carries its docs citation and status.

What this proves:
- each of the seven voices has a table with a citation and status for all seven neutral tags,
  and the translations match the documented quick view;
- a neutral tag a voice does not support is dropped and never reaches the voice; text without
  a neutral tag comes back byte-identical;
- with TTS_TAGS_ENABLED off (the default) the text sent is byte-identical to today and the
  brain prompt is exactly today's prompt;
- with TTS_TAGS_ENABLED on the brain gets a block naming only the active voice's supported
  neutral tags (never a provider's syntax) and the cap, and only when the table has sounds;
- 20 recorded sample replies (local Ollama mistral:latest, temperature 0, fixed seed; see
  bench/tags/check_brain_tags.py) use only allowed tags within the cap and translate cleanly.
"""
import asyncio
import json
import pathlib

import pytest

from voice import pipeline, providers, slots, tags

BRAIN_KEY = "TEST_BRAIN_KEY"  # made-up env name, never a real key
ROOT = pathlib.Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/voice/fixtures/tag_brain_replies.json"

SETTINGS = ("TTS_PROVIDER", "TTS_TAGS_ENABLED", "TTS_TAGS_MAX_PER_REPLY", "SPEAKING_STYLE",
            "ELEVENLABS_TTS_MODEL", "INWORLD_MODEL", "CARTESIA_MODEL", "INWORLD_VOICE",
            "CARTESIA_VOICE_ID", "ELEVENLABS_VOICE_ID", "ELEVENLABS_PAUSE_STYLE",
            "ELEVENLABS_BREAK_S", "ELEVENLABS_LONG_BREAK_S", "BRAIN_PROVIDER",
            "FIREWORKS_BRAIN_MODEL", "FIREWORKS_REASONING_EFFORT", "GROQ_BRAIN_MODEL",
            "GROQ_REASONING_EFFORT")


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for name in SETTINGS + (providers.ELEVENLABS_KEY_NAME, providers.INWORLD_KEY_NAME,
                            providers.CARTESIA_KEY_NAME, BRAIN_KEY):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setitem(providers._fallback, "tts", False)
    monkeypatch.setitem(providers._fallback, "stt", False)


# ---------- The registry and the documented tables ----------

DOCUMENTED_TABLES = ("inworld-tts-2", "sonic-3.6", "elevenlabs-v2", "elevenlabs-v3v4",
                     "orpheus", "dia", "kokoro")

# The quick view of bench/tag-tables/tag-tables.md, cell for cell (None = dropped).
QUICK_VIEW = {
    "inworld-tts-2": {
        "breath": "[takes a breath in]", "deep breath": None, "sigh": "[sigh]", "chuckle": "[chuckle]",
        "laugh": "[laugh]", "short pause": '<break time="400ms" />',
        "long pause": '<break time="800ms" />'},
    "sonic-3.6": {
        "breath": None, "deep breath": None, "sigh": None, "chuckle": None,
        "laugh": "[laughter]", "short pause": '<break time="400ms"/>',
        "long pause": '<break time="800ms"/>'},
    "elevenlabs-v2": {
        "breath": None, "deep breath": None, "sigh": None, "chuckle": None, "laugh": None,
        "short pause": '<break time="0.4s" />', "long pause": '<break time="0.8s" />'},
    "elevenlabs-v3v4": {
        "breath": "[exhales]", "deep breath": "[exhales]", "sigh": "[sighs]",
        "chuckle": "[laughs]", "laugh": "[laughs]", "short pause": "…", "long pause": "… …"},
    "orpheus": {
        "breath": None, "deep breath": None, "sigh": "<sigh>", "chuckle": "<chuckle>",
        "laugh": "<laugh>", "short pause": None, "long pause": None},
    "dia": {
        "breath": "(inhales)", "deep breath": "(inhales) (exhales)", "sigh": "(sighs)",
        "chuckle": "(chuckle)", "laugh": "(laughs)", "short pause": None, "long pause": None},
    "kokoro": {tag: None for tag in tags.NEUTRAL_TAGS},
}


def test_every_voice_has_a_table_with_citation_and_status_for_all_seven_tags():
    assert set(tags.TABLES) == set(DOCUMENTED_TABLES)
    for key in DOCUMENTED_TABLES:
        table = tags.TABLES[key]
        assert set(table.cells) == set(tags.NEUTRAL_TAGS), key
        assert table.docs and all(url.startswith("https://") for url in table.docs), key
        for neutral, cell in table.cells.items():
            assert cell.source.strip(), f"{key}.{neutral} has no citation"
            assert cell.status.strip(), f"{key}.{neutral} has no status"
            assert cell.checked == "2026-12-20", f"{key}.{neutral} has no check date"
            if cell.translation is None:
                assert cell.status == tags.DROPPED
                assert "https://" in cell.source, f"{key}.{neutral} has no docs URL"
            else:
                assert cell.status != tags.DROPPED
                assert "https://" in cell.source, f"{key}.{neutral} has no docs URL"


@pytest.mark.parametrize("key", DOCUMENTED_TABLES)
def test_translations_match_the_documented_quick_view(key):
    table = tags.TABLES[key]
    for neutral in tags.NEUTRAL_TAGS:
        assert table.cell(neutral).translation == QUICK_VIEW[key][neutral], (key, neutral)


def test_sounds_and_supported_tags_per_voice():
    assert tags.TABLES["inworld-tts-2"].sounds == ("breath", "sigh", "chuckle", "laugh")
    assert tags.TABLES["sonic-3.6"].sounds == ("laugh",)
    assert tags.TABLES["elevenlabs-v2"].sounds == ()
    assert not tags.TABLES["elevenlabs-v2"].has_sounds
    assert tags.TABLES["elevenlabs-v2"].supported == ("short pause", "long pause")
    assert tags.TABLES["elevenlabs-v3v4"].sounds == tags.SOUND_TAGS
    assert tags.TABLES["orpheus"].sounds == ("sigh", "chuckle", "laugh")
    assert tags.TABLES["dia"].sounds == tags.SOUND_TAGS
    assert tags.TABLES["kokoro"].supported == ()
    assert not tags.TABLES["kokoro"].has_sounds


def test_tables_are_chosen_from_settings_not_voice_names_in_the_call_path(monkeypatch):
    # Kokoro (today's default) and the hosted voices each resolve through TTS_PROVIDER.
    assert tags.active_table().key == "kokoro"
    monkeypatch.setenv("TTS_PROVIDER", "inworld")
    assert tags.active_table().key == "inworld-tts-2"
    monkeypatch.setenv("TTS_PROVIDER", "cartesia")
    assert tags.active_table().key == "sonic-3.6"
    monkeypatch.setenv("TTS_PROVIDER", "elevenlabs")
    assert tags.active_table().key == "elevenlabs-v2"  # default Flash v2.5: breaks only
    monkeypatch.setenv("ELEVENLABS_TTS_MODEL", "eleven_multilingual_v2")
    assert tags.active_table().key == "elevenlabs-v2"
    monkeypatch.setenv("ELEVENLABS_TTS_MODEL", "eleven_v3")
    assert tags.active_table().key == "elevenlabs-v3v4"
    monkeypatch.setenv("ELEVENLABS_TTS_MODEL", "eleven_v4")
    assert tags.active_table().key == "elevenlabs-v3v4"
    monkeypatch.setenv("ELEVENLABS_TTS_MODEL", "eleven_v3_turbo")
    assert tags.active_table().key == "elevenlabs-v3v4"
    # A model the docs do not cover gets every tag dropped, so no tag reaches that voice.
    monkeypatch.setenv("ELEVENLABS_TTS_MODEL", "eleven_unknown_model")
    assert tags.active_table().supported == ()
    monkeypatch.setenv("TTS_PROVIDER", "inworld")
    monkeypatch.setenv("INWORLD_MODEL", "inworld-tts-1")
    assert tags.active_table().supported == ()
    monkeypatch.setenv("INWORLD_MODEL", "inworld-tts-2-flash")
    assert tags.active_table().key == "inworld-tts-2"
    monkeypatch.setenv("TTS_PROVIDER", "cartesia")
    monkeypatch.setenv("CARTESIA_MODEL", "sonic-2")
    assert tags.active_table().supported == ()
    with pytest.raises(ValueError, match="unknown voice"):
        tags.table_for("nope")


def test_a_kokoro_call_that_failed_over_to_elevenlabs_translates_for_elevenlabs(monkeypatch):
    monkeypatch.setitem(providers._fallback, "tts", True)
    assert tags.active_table().key == "elevenlabs-v2"
    monkeypatch.setenv("ELEVENLABS_TTS_MODEL", "eleven_v3")
    assert tags.active_table().key == "elevenlabs-v3v4"


# ---------- The translator ----------

ALL_TAGS = ("[breath] [deep breath] [sigh] [chuckle] [laugh] [short pause] [long pause]")


@pytest.mark.parametrize("key", DOCUMENTED_TABLES)
def test_translate_maps_supported_tags_and_drops_the_rest(key):
    table = tags.TABLES[key]
    out = tags.translate(ALL_TAGS, table)
    for neutral in tags.NEUTRAL_TAGS:
        markup = table.cell(neutral).translation
        if markup is None:
            assert neutral not in out, f"{key}: dropped tag {neutral!r} reached the voice"
            assert f"[{neutral}]" not in out
        else:
            assert markup in out, f"{key}: {neutral} not translated to {markup!r}"
    # Nothing bracketed survives unless the table itself uses brackets.
    for token in __import__("re").findall(r"\[[^\]]*\]", out):
        assert any(cell.translation and token in cell.translation
                   for cell in table.cells.values()), f"{key}: {token} leaked"


@pytest.mark.parametrize("key", DOCUMENTED_TABLES)
def test_unsupported_tags_never_reach_the_voice(key):
    table = tags.TABLES[key]
    for neutral in tags.NEUTRAL_TAGS:
        if table.cell(neutral).translation is None:
            sent = tags.translate(f"Well [sigh] hello [{neutral}] there.", table)
            assert f"[{neutral}]" not in sent and neutral not in sent.replace("[sigh]", ""), \
                (key, neutral, sent)


@pytest.mark.parametrize("key", DOCUMENTED_TABLES)
def test_text_without_a_neutral_tag_is_byte_identical(key):
    for text in ("That sounds like a long day.", "", "Oh, I see. [pause] Tell me more.",
                 "She said [something] and left.", "A <break time=\"1s\" /> tag."):
        assert tags.translate(text, tags.TABLES[key]) == text


def test_translate_examples_for_the_hosted_voices():
    text = "Oh [sigh], that's heavy [long pause] I'm here [breath] for you."
    assert tags.translate(text, tags.TABLES["inworld-tts-2"]) == (
        'Oh [sigh], that\'s heavy <break time="800ms" /> I\'m here [takes a breath in] for you.')
    assert tags.translate(text, tags.TABLES["sonic-3.6"]) == (
        'Oh, that\'s heavy <break time="800ms"/> I\'m here for you.')
    assert tags.translate(text, tags.TABLES["elevenlabs-v2"]) == (
        'Oh, that\'s heavy <break time="0.8s" /> I\'m here for you.')
    assert tags.translate(text, tags.TABLES["elevenlabs-v3v4"]) == (
        "Oh [sighs], that's heavy … … I'm here [exhales] for you.")
    assert tags.translate(text, tags.TABLES["orpheus"]) == (
        "Oh <sigh>, that's heavy I'm here for you.")
    assert tags.translate(text, tags.TABLES["dia"]) == (
        "Oh (sighs), that's heavy I'm here (inhales) for you.")
    assert tags.translate(text, tags.TABLES["kokoro"]) == (
        "Oh, that's heavy I'm here for you.")


def test_translate_forgives_case_and_spacing_and_tidies():
    table = tags.TABLES["inworld-tts-2"]
    assert tags.translate("Hello [ SIGH ] there", table) == "Hello [sigh] there"
    assert tags.translate("Hello[Deep   Breath], friend.", table) == "Hello, friend."
    assert tags.translate("[chuckle] Oh, hello.", table) == "[chuckle] Oh, hello."
    assert tags.translate("I see [laugh].", table) == "I see [laugh]."
    assert tags.neutral_tags_in("A [sigh] and a [Short Pause] and [pause].") == [
        "sigh", "short pause"]  # [pause] is a speaking-style marker, not a neutral tag


# ---------- The settings ----------

def test_tags_switch_is_off_by_default_and_reads_on_off(monkeypatch):
    assert tags.tags_enabled() is False
    for value in ("", "off", "OFF", "0", "false", "no"):
        monkeypatch.setenv("TTS_TAGS_ENABLED", value)
        assert tags.tags_enabled() is False, value
    for value in ("on", "ON", "1", "true", "yes"):
        monkeypatch.setenv("TTS_TAGS_ENABLED", value)
        assert tags.tags_enabled() is True, value


def test_a_bad_tags_switch_names_the_setting_only(monkeypatch):
    monkeypatch.setenv("TTS_TAGS_ENABLED", "sometimes")
    with pytest.raises(ValueError, match="TTS_TAGS_ENABLED") as caught:
        tags.tags_enabled()
    assert "sometimes" not in str(caught.value)


def test_tag_cap_setting_defaults_to_two_and_refuses_bad_values(monkeypatch):
    assert tags.max_tags_per_reply() == 2
    monkeypatch.setenv("TTS_TAGS_MAX_PER_REPLY", "3")
    assert tags.max_tags_per_reply() == 3
    for bad in ("0", "9", "-1", "two", "2.5"):
        monkeypatch.setenv("TTS_TAGS_MAX_PER_REPLY", bad)
        with pytest.raises(ValueError, match="TTS_TAGS_MAX_PER_REPLY") as caught:
            tags.max_tags_per_reply()
        assert bad not in str(caught.value)


# ---------- Just before sending: the speech transform ----------

def transform(text, monkeypatch, provider, model=""):
    monkeypatch.setenv("TTS_PROVIDER", provider)
    if model:
        monkeypatch.setenv("ELEVENLABS_TTS_MODEL", model)
    return asyncio.run(providers._speech_transform(text, "sentence"))


def test_switch_off_sends_exactly_todays_text(monkeypatch):
    text = "Oh [sigh], that's heavy [long pause] I'm here [breath]."
    # Today's code does not know neutral tags: they pass through untouched; only the
    # speaking-style markers are turned into the voice's pause form.
    _, long_s = providers.break_times()
    assert transform(text, monkeypatch, "elevenlabs") == (
        f"Oh [sigh], that's heavy <break time=\"{long_s:.1f}s\" /> I'm here [breath].")
    assert transform(text, monkeypatch, "inworld") == (
        "Oh [sigh], that's heavy I'm here [breath].")
    assert transform(text, monkeypatch, "kokoro") == (
        "Oh [sigh], that's heavy. I'm here [breath].")
    assert transform(text, monkeypatch, "cartesia") == (
        "Oh [sigh], that's heavy I'm here [breath].")
    for value in ("", "off", "0", "false"):
        monkeypatch.setenv("TTS_TAGS_ENABLED", value)
        assert transform(text, monkeypatch, "inworld") == (
            "Oh [sigh], that's heavy I'm here [breath].")
    # With no neutral tags ([pause] is a speaking-style marker, not a neutral tag), on and
    # off send the same bytes. ([long pause] IS a neutral tag: with tags on it follows the
    # voice's table, e.g. 0.8s for ElevenLabs rather than the ELEVENLABS_LONG_BREAK_S 0.9s.)
    plain = "Oh [pause] that's hard.[pause] I'm here."
    for provider in ("elevenlabs", "inworld", "kokoro"):
        monkeypatch.delenv("TTS_TAGS_ENABLED", raising=False)
        off = transform(plain, monkeypatch, provider)
        monkeypatch.setenv("TTS_TAGS_ENABLED", "on")
        on = transform(plain, monkeypatch, provider)
        assert on == off, provider


def test_switch_on_translates_just_before_sending(monkeypatch):
    monkeypatch.setenv("TTS_TAGS_ENABLED", "on")
    text = "Oh [sigh], that's heavy [long pause] I'm here [breath]."
    assert transform(text, monkeypatch, "inworld") == (
        'Oh [sigh], that\'s heavy <break time="800ms" /> I\'m here [takes a breath in].')
    assert transform(text, monkeypatch, "cartesia") == (
        "Oh, that's heavy <break time=\"800ms\"/> I'm here.")
    assert transform(text, monkeypatch, "elevenlabs") == (
        'Oh, that\'s heavy <break time="0.8s" /> I\'m here.')
    assert transform(text, monkeypatch, "elevenlabs", "eleven_v3") == (
        "Oh [sighs], that's heavy … … I'm here [exhales].")
    assert transform(text, monkeypatch, "kokoro") == "Oh, that's heavy I'm here."


def test_a_pause_tag_opening_a_reply_is_not_read_aloud_by_elevenlabs(monkeypatch):
    monkeypatch.setenv("TTS_TAGS_ENABLED", "on")
    assert transform("[short pause] Oh, hello.", monkeypatch, "elevenlabs") == "Oh, hello."
    assert transform("[short pause] Oh, hello.", monkeypatch, "inworld") == (
        '<break time="400ms" /> Oh, hello.')


# ---------- The brain's prompt block ----------

def asked(monkeypatch, companion_context=None):
    seen = {}

    async def fake(**kwargs):
        seen.update(kwargs)
        message = type("M", (), {"content": "Hello."})
        return type("R", (), {"choices": [type("C", (), {"message": message})]})

    monkeypatch.setattr(pipeline.litellm, "acompletion", fake)
    monkeypatch.setattr(pipeline, "_pace", pipeline.Pace())
    monkeypatch.setenv(BRAIN_KEY, "not-a-real-key")
    brain = pipeline.Brain(None, BRAIN_KEY, companion_context=companion_context)
    asyncio.run(brain._write([{"role": "user", "content": "Hi."}]))
    return seen["messages"][0]["content"]


def test_prompt_is_identical_to_today_when_switch_is_off(monkeypatch):
    for provider in ("kokoro", "inworld", "cartesia", "elevenlabs"):
        monkeypatch.setenv("TTS_PROVIDER", provider)
        assert asked(monkeypatch) == pipeline.PROMPT, provider
    monkeypatch.setenv("TTS_PROVIDER", "inworld")
    for value in ("", "off", "0", "false"):
        monkeypatch.setenv("TTS_TAGS_ENABLED", value)
        assert asked(monkeypatch) == pipeline.PROMPT, value
    monkeypatch.setenv("ELEVENLABS_TTS_MODEL", "eleven_v3")
    monkeypatch.setenv("TTS_PROVIDER", "elevenlabs")
    assert asked(monkeypatch) == pipeline.PROMPT


def test_prompt_block_is_sent_only_when_on_and_the_voice_has_sounds(monkeypatch):
    monkeypatch.setenv("TTS_TAGS_ENABLED", "on")
    monkeypatch.setenv("TTS_PROVIDER", "inworld")
    assert asked(monkeypatch) == pipeline.PROMPT + "\n\n" + tags.prompt_block()
    # ElevenLabs v2 (today's default) has breaks only, no sounds: no block.
    monkeypatch.setenv("TTS_PROVIDER", "elevenlabs")
    assert asked(monkeypatch) == pipeline.PROMPT
    # ElevenLabs v3 has sounds: block.
    monkeypatch.setenv("ELEVENLABS_TTS_MODEL", "eleven_v3")
    assert asked(monkeypatch).startswith(pipeline.PROMPT + "\n\nSpoken tags:")
    # Kokoro has no tags at all: no block.
    monkeypatch.delenv("ELEVENLABS_TTS_MODEL")
    monkeypatch.setenv("TTS_PROVIDER", "kokoro")
    assert asked(monkeypatch) == pipeline.PROMPT
    # Cartesia has one sound ([laughter] for laugh): block.
    monkeypatch.setenv("TTS_PROVIDER", "cartesia")
    assert asked(monkeypatch).startswith(pipeline.PROMPT + "\n\nSpoken tags:")


def test_prompt_block_names_only_allowed_neutral_tags_and_the_cap(monkeypatch):
    monkeypatch.setenv("TTS_TAGS_ENABLED", "on")
    monkeypatch.setenv("TTS_PROVIDER", "inworld")
    block = tags.prompt_block()
    for neutral in ("breath", "sigh", "chuckle", "laugh", "short pause", "long pause"):
        assert f"[{neutral}]" in block
    assert "[deep breath]" not in block  # dropped for Inworld
    assert "at most 2" in block
    # Never a provider's syntax.
    for provider_markup in ("[breathe]", "[takes a breath in]", "[laughter]", "[exhales]", "[sighs]", "[laughs]",
                            "(inhales)", "<sigh>", "<break", "…"):
        assert provider_markup not in block, provider_markup
    # Cartesia's block offers only the tags Cartesia supports.
    monkeypatch.setenv("TTS_PROVIDER", "cartesia")
    cartesia = tags.prompt_block()
    assert "[laugh]" in cartesia and "[short pause]" in cartesia and "[long pause]" in cartesia
    for absent in ("[breath]", "[deep breath]", "[sigh]", "[chuckle]"):
        assert absent not in cartesia
    # The cap comes from the setting.
    monkeypatch.setenv("TTS_TAGS_MAX_PER_REPLY", "4")
    assert "at most 4" in tags.prompt_block()
    # ElevenLabs v3/v4 offers all seven neutral tags.
    monkeypatch.setenv("TTS_PROVIDER", "elevenlabs")
    monkeypatch.setenv("ELEVENLABS_TTS_MODEL", "eleven_v3")
    v3 = tags.prompt_block()
    assert all(f"[{neutral}]" in v3 for neutral in tags.NEUTRAL_TAGS)


def test_prompt_block_sits_after_the_style_line_and_before_the_brief(monkeypatch):
    monkeypatch.setenv("TTS_TAGS_ENABLED", "on")
    monkeypatch.setenv("TTS_PROVIDER", "inworld")
    monkeypatch.setenv("SPEAKING_STYLE", "natural")
    from voice import style
    system = asked(monkeypatch)
    assert system == pipeline.PROMPT + "\n\n" + style.NATURAL + "\n\n" + tags.prompt_block()


# ---------- 20 sample replies (recorded, fixed seed) ----------

def test_20_sample_replies_use_only_allowed_tags_within_the_cap(monkeypatch):
    data = json.loads(FIXTURE.read_text())
    assert data["model"] and data["seed"] == 1234 and len(data["replies"]) == 20
    assert data["passed"] is True and data["failures"] == []
    monkeypatch.setenv("TTS_TAGS_ENABLED", "on")
    monkeypatch.setenv("TTS_PROVIDER", "inworld")
    table = tags.active_table()
    assert data["prompt_block"] == tags.prompt_block(), "the recorded block is stale"
    assert data["cap"] == tags.max_tags_per_reply()
    provider_markup = {cell.translation for cell in table.cells.values() if cell.translation}
    used_total = 0
    for row in data["replies"]:
        reply = row["reply"]
        used = tags.neutral_tags_in(reply)
        assert used == row["tags"]
        assert len(used) <= data["cap"], reply
        assert all(tag in table.supported for tag in used), reply
        # No bracketed word other than an allowed neutral tag.
        for token in __import__("re").findall(r"\[[^\]]*\]", reply):
            assert token[1:-1].strip().lower() in table.supported, (token, reply)
        # What the voice gets carries only the Inworld table's own markup.
        sent = tags.translate(reply, table)
        for token in __import__("re").findall(r"\[[^\]]*\]", sent):
            assert token in provider_markup, (token, sent)
        assert "<break" not in sent or "short pause" in used or "long pause" in used
        used_total += len(used)
    assert used_total > 0, "the 20 replies never used a tag: the check would prove nothing"
