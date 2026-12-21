"""Tag language: one neutral set of tags, one documented translation table per voice.

Staged development plan, "Tag language and translation tables" and "Foundation detail: one
tag language and live switches". The companion writes only seven neutral tags:

    [breath] [deep breath] [sigh] [chuckle] [laugh] [short pause] [long pause]

Each voice slot translates them just before sending, using the table built from that
provider's own docs (bench/tag-tables/tag-tables.md, checked 2026-12-20). Every table cell
carries its docs citation and status. A tag a voice does not support is dropped and never
reaches the voice. The table is the only place a provider's syntax appears; the brain only
ever hears the neutral names.

Settings (all names here, no voice names in the call path):
    TTS_TAGS_ENABLED          on | off (default off): off means translate() returns the text
                              exactly as it came, so the text sent is byte-identical to today
    TTS_TAGS_MAX_PER_REPLY    how many tags the brain is told it may use in one reply (default 2)
    TTS_PROVIDER, ELEVENLABS_TTS_MODEL, INWORLD_MODEL, CARTESIA_MODEL (existing settings)
                              choose the active voice's table

The brain hears about tags only when TTS_TAGS_ENABLED is on AND the active voice's table has
sounds (prompt_block()); otherwise its prompt is exactly as it is today.
"""
import dataclasses
import os
import re

ENABLED_SETTING = "TTS_TAGS_ENABLED"
CAP_SETTING = "TTS_TAGS_MAX_PER_REPLY"
DEFAULT_CAP = 2
MAX_CAP = 5
# TTS_TAGS_ENABLED values (a dict so the words stay keys, not bare string constants).
SWITCH_VALUES = {"": False, "0": False, "off": False, "false": False, "no": False,
                 "1": True, "on": True, "true": True, "yes": True}

# When the brain should reach for each neutral tag (shown in the prompt block; neutral words
# only, never a provider's syntax). Its keys are the seven neutral tags, in table order.
WHEN = {
    "breath": "a quiet breath, now and then",
    "deep breath": "a slow, deeper breath before something important",
    "sigh": "a sigh after something sad or tiring",
    "chuckle": "a small laugh at something lightly funny",
    "laugh": "a full laugh at something funny",
    "short pause": "a short pause where a person would pause",
    "long pause": "a longer pause after something heavy",
}
NEUTRAL_TAGS = tuple(WHEN)
SOUND_TAGS = NEUTRAL_TAGS[:5]  # breath, deep breath, sigh, chuckle, laugh
PAUSE_TAGS = NEUTRAL_TAGS[5:]  # short pause, long pause

# Neutral tags as the companion writes them: [breath], [deep breath], [short pause], ...
# Case and inner spacing are forgiven (like voice/style.py's markers); [pause] is not a
# neutral tag and is left to the speaking-style markers.
_TAG = re.compile(
    r"\s*\[\s*(deep\s+breath|short\s+pause|long\s+pause|breath|sigh|chuckle|laugh)\s*\]\s*",
    re.IGNORECASE)

DOCUMENTED = "documented"
TEST_CALL = "to be confirmed by test call"
DROPPED = "dropped (no docs)"
CHECKED = "2026-12-20"
# Inworld sound tags heard by JM in a blind scan of all 44 clips (bench/inworld/tagcheck,
# 2026-12-21): each produced its sound and none was read aloud. Pass/fail scan, no per-clip
# numbers; every tag also lengthens the whole sentence (spoken time median +11%, worst +30%;
# total median +21%, worst +39%; directed clips up to +67% spoken, 1.7x total), so use them
# sparingly. The docs were still checked on 2026-12-20 (Cell.checked).
INWORLD_HEARD = ("confirmed by ear 2026-12-21: JM's scan of 44 clips heard the sound, "
                 "never read aloud; stretches the sentence — use sparingly")
# The Inworld breath cell (breath markup 06, 2026-12-21): the docs' [breathe] measured as a
# fading exhale and JM heard it as a sigh; the free-form "[takes a breath in]" (probe clip 06)
# was voiced as a short breath in and JM kept it by ear (bench/breath-placement-v3/scores.md).
INWORLD_BREATH_IN = ("JM's ear 2026-12-21: clip 06 heard as breathing in (0.90 s / 0.82 s voiced "
                     "in the probe); free-form, not a documented tag")


@dataclasses.dataclass(frozen=True)
class Cell:
    """One table cell: the provider markup (None = dropped), its docs citation, its status."""
    translation: str | None
    source: str
    status: str
    checked: str = CHECKED

    @property
    def supported(self):
        return self.translation is not None


@dataclasses.dataclass(frozen=True)
class TagTable:
    """One voice's translation table: all seven neutral tags, each with its citation/status."""
    key: str
    voice: str  # the voice slot name it belongs to (inworld, cartesia, elevenlabs, orpheus, dia, kokoro)
    model: str  # the model(s) the docs cover
    docs: tuple
    cells: dict  # neutral tag -> Cell

    def cell(self, neutral):
        return self.cells[neutral]

    @property
    def supported(self):
        """Neutral tags this voice can render, in table order (sounds and pauses)."""
        return tuple(tag for tag in NEUTRAL_TAGS if self.cells[tag].supported)

    @property
    def sounds(self):
        """Neutral sound tags this voice can render, in table order."""
        return tuple(tag for tag in SOUND_TAGS if self.cells[tag].supported)

    @property
    def has_sounds(self):
        """Whether the voice has any sound (breath, sigh, chuckle, laugh) in its table."""
        return bool(self.sounds)


def _dropped(why):
    return Cell(None, why, DROPPED)


# ---------- Inworld TTS-2 (inworld-tts-2) ----------
_INWORLD_MARKUPS = "https://docs.inworld.ai/tts/capabilities/audio-markups"
_INWORLD_PAUSES = "https://docs.inworld.ai/tts/capabilities/pause-controls"
_INWORLD = TagTable(
    key="inworld-tts-2", voice="inworld", model="inworld-tts-2",
    docs=(_INWORLD_MARKUPS, _INWORLD_PAUSES),
    cells={
        "breath": Cell("[takes a breath in]", f"{_INWORLD_MARKUPS} — free-form instruction, not "
                       "a documented tag; JM picked it by ear (breath markup 06, 2026-12-21) as "
                       "a short breath in", INWORLD_BREATH_IN),
        "deep breath": _dropped(f"{_INWORLD_MARKUPS} — no deep-breath tag; [takes a breath in] "
                                "is the only breath sound"),
        "sigh": Cell("[sigh]", f"{_INWORLD_MARKUPS} — recognized non-verbal, one of the six "
                     "most reliable", INWORLD_HEARD),
        "chuckle": Cell("[chuckle]", f"{_INWORLD_MARKUPS} — in the recognized non-verbal list "
                        "(Laughter), not among the six called most reliable", INWORLD_HEARD),
        "laugh": Cell("[laugh]", f"{_INWORLD_MARKUPS} — recognized non-verbal, one of the six "
                      "most reliable", INWORLD_HEARD),
        "short pause": Cell('<break time="400ms" />', f"{_INWORLD_PAUSES} — SSML break tags; "
                            "the page does not name models → confirm on test call",
                            f"{DOCUMENTED}; page does not name models"),
        "long pause": Cell('<break time="800ms" />', f"{_INWORLD_PAUSES} — break time in ms or "
                           "s, each break at most 10 s; the page does not name models → "
                           "confirm on test call", f"{DOCUMENTED}; page does not name models"),
    })

# ---------- Cartesia Sonic 3.6 (sonic-3.6) ----------
_CARTESIA_EMOTION = "https://docs.cartesia.ai/build-with-cartesia/sonic-3/volume-speed-emotion"
_CARTESIA_SSML = "https://docs.cartesia.ai/build-with-cartesia/sonic-3/ssml-tags"
_CARTESIA = TagTable(
    key="sonic-3.6", voice="cartesia", model="sonic-3.6",
    docs=(_CARTESIA_EMOTION, _CARTESIA_SSML),
    cells={
        "breath": _dropped(f"{_CARTESIA_EMOTION} and {_CARTESIA_SSML} — no breath tag on either page"),
        "deep breath": _dropped(f"{_CARTESIA_EMOTION} and {_CARTESIA_SSML} — no breath tag on "
                                "either page"),
        "sigh": _dropped(f"{_CARTESIA_EMOTION} and {_CARTESIA_SSML} — no sigh tag on either page"),
        "chuckle": _dropped(f"{_CARTESIA_EMOTION} — only non-verbal tag documented is [laughter]"),
        "laugh": Cell("[laughter]", f"{_CARTESIA_EMOTION} — \"Insert [laughter] in your "
                      "transcript to make the model laugh.\"", TEST_CALL),
        "short pause": Cell('<break time="400ms"/>', f"{_CARTESIA_SSML} — time in s or ms; "
                            "model applicability not stated → confirm on test call",
                            f"{DOCUMENTED}; model applicability not stated"),
        "long pause": Cell('<break time="800ms"/>', f"{_CARTESIA_SSML} — same time attribute, "
                           "breaks capped at 30 s; model applicability not stated → confirm on "
                           "test call", f"{DOCUMENTED}; model applicability not stated"),
    })

# ---------- ElevenLabs Multilingual v2 (today's default; Flash v2 / v2.5 too) ----------
_ELEVEN_PAUSES = ("https://elevenlabs.io/docs/help-center/product/core-capabilities/"
                  "text-to-speech/how-can-i-add-pauses")
_ELEVEN_TAGS = ("https://elevenlabs.io/docs/help-center/product/core-capabilities/"
                "text-to-speech/how-do-audio-tags-work-with-eleven-v3-and-v4")
_ELEVEN_BREATH = ("https://elevenlabs.io/docs/help-center/product/core-capabilities/"
                  "text-to-speech/can-you-make-voices-produce-the-sound-of-breathing")
_ELEVEN_PROMPTING = "https://elevenlabs.io/docs/best-practices/prompting/eleven-v3"
_ELEVEN_BLOG = "https://elevenlabs.io/blog/elevenlabs-audio-tags-list"

_NO_V2_SOUND = (f"{_ELEVEN_TAGS} — audio tags are documented for Eleven v3 and v4; no sound "
                "tags documented for Multilingual v2")
_ELEVENLABS_V2 = TagTable(
    key="elevenlabs-v2", voice="elevenlabs", model="eleven_multilingual_v2 / eleven_flash_v2_5",
    docs=(_ELEVEN_PAUSES, _ELEVEN_TAGS),
    cells={
        "breath": _dropped(_NO_V2_SOUND),
        "deep breath": _dropped(_NO_V2_SOUND),
        "sigh": _dropped(_NO_V2_SOUND),
        "chuckle": _dropped(_NO_V2_SOUND),
        "laugh": _dropped(_NO_V2_SOUND),
        "short pause": Cell('<break time="0.4s" />', f"{_ELEVEN_PAUSES} — SSML break tag "
                            "syntax on Multilingual v2, Flash v2 and Flash v2.5; pauses up to "
                            "3 s", DOCUMENTED),
        "long pause": Cell('<break time="0.8s" />', f"{_ELEVEN_PAUSES} — same page, up to 3 s",
                           DOCUMENTED),
    })

# ---------- ElevenLabs v3 / v4 ----------
_ELEVENLABS_V3V4 = TagTable(
    key="elevenlabs-v3v4", voice="elevenlabs", model="eleven_v3 / eleven_v4",
    docs=(_ELEVEN_TAGS, _ELEVEN_BREATH, _ELEVEN_PROMPTING, _ELEVEN_BLOG),
    cells={
        "breath": Cell("[exhales]", f"{_ELEVEN_BREATH} — audio tags such as [sighs] or "
                       "[exhales] add breathing; no [breathes] documented", TEST_CALL),
        "deep breath": Cell("[exhales]", f"{_ELEVEN_BREATH} — [exhales] is the documented "
                            "breathing tag; [inhales deeply]/[exhales sharply] only in the "
                            "example Enhance prompt", TEST_CALL),
        "sigh": Cell("[sighs]", f"{_ELEVEN_TAGS} — [sighs] under human reactions; also "
                     f"{_ELEVEN_BREATH}", TEST_CALL),
        "chuckle": Cell("[laughs]", f"{_ELEVEN_TAGS} — [laughs] under human reactions; "
                        "[chuckles] only in the example Enhance prompt", TEST_CALL),
        "laugh": Cell("[laughs]", f"{_ELEVEN_TAGS} — [laughs] listed; prompting page adds "
                      "[laughs harder], [starts laughing]", TEST_CALL),
        "short pause": Cell("…", f"{_ELEVEN_PROMPTING} — v3/v4 do not support SSML break tags; "
                            "use punctuation (ellipses) for pauses; tag form to be confirmed",
                            f"{DOCUMENTED} (punctuation)"),
        "long pause": Cell("… …", f"{_ELEVEN_PROMPTING} — same; the blog lists [long pause] on "
                           "v4; tag form to be confirmed", f"{DOCUMENTED} (punctuation)"),
    })

# ---------- Orpheus (finetune-prod) ----------
_ORPHEUS_README = "https://cdn.jsdelivr.net/gh/canopyai/orpheus-tts@main/README.md"
_ORPHEUS = TagTable(
    key="orpheus", voice="orpheus", model="finetune-prod", docs=(_ORPHEUS_README,),
    cells={
        "breath": _dropped(f"{_ORPHEUS_README} — eight emotive tags, none for breath"),
        "deep breath": _dropped(f"{_ORPHEUS_README} — eight emotive tags, none for breath"),
        "sigh": Cell("<sigh>", f"{_ORPHEUS_README} — \"you can additionally add the following "
                     "emotive tags: <laugh>, <chuckle>, <sigh>, …\"",
                     f"{DOCUMENTED}; reliability not stated"),
        "chuckle": Cell("<chuckle>", f"{_ORPHEUS_README} — same list",
                        f"{DOCUMENTED}; reliability not stated"),
        "laugh": Cell("<laugh>", f"{_ORPHEUS_README} — same list",
                      f"{DOCUMENTED}; reliability not stated"),
        "short pause": _dropped(f"{_ORPHEUS_README} — no pause tag and no pause or punctuation "
                                "guidance"),
        "long pause": _dropped(f"{_ORPHEUS_README} — no pause tag and no pause or punctuation "
                               "guidance"),
    })

# ---------- Dia (nari-labs/Dia-1.6B-0626) ----------
_DIA = "https://raw.githubusercontent.com/nari-labs/dia/HEAD/README.md"
_DIA = TagTable(
    key="dia", voice="dia", model="Dia-1.6B-0626", docs=(_DIA,),
    cells={
        "breath": Cell("(inhales)", f"{_DIA} — recognized non-verbal list includes (inhales), "
                       "(exhales)", TEST_CALL),
        "deep breath": Cell("(inhales) (exhales)", f"{_DIA} — both are in the recognized list",
                            TEST_CALL),
        "sigh": Cell("(sighs)", f"{_DIA} — (sighs) in the recognized list", TEST_CALL),
        "chuckle": Cell("(chuckle)", f"{_DIA} — list has (chuckle) (singular), not (chuckles)",
                        TEST_CALL),
        "laugh": Cell("(laughs)", f"{_DIA} — (laughs) in the recognized list and sample script",
                      TEST_CALL),
        "short pause": _dropped(f"{_DIA} — no pause tag and no pause or punctuation guidance"),
        "long pause": _dropped(f"{_DIA} — no pause tag and no pause or punctuation guidance"),
    })

# ---------- Kokoro ----------
_KOKORO = "https://github.com/hexgrad/kokoro"
_KOKORO = TagTable(
    key="kokoro", voice="kokoro", model="Kokoro", docs=(_KOKORO,),
    cells={tag: _dropped(f"{_KOKORO} — plain text only, no tags documented")
           for tag in NEUTRAL_TAGS})

TABLES = {table.key: table for table in
          (_INWORLD, _CARTESIA, _ELEVENLABS_V2, _ELEVENLABS_V3V4, _ORPHEUS, _DIA, _KOKORO)}

# One table per voice slot name; ElevenLabs picks by model (v3/v4 vs v2 family).
VOICE_TABLES = {"inworld": "inworld-tts-2", "cartesia": "sonic-3.6",
                "elevenlabs": "elevenlabs-v2", "orpheus": "orpheus", "dia": "dia",
                "kokoro": "kokoro"}


def _no_tags_table(voice, model):
    """A voice or model no table covers: every tag dropped (no docs), so no tag reaches it."""
    label = model or "(unspecified)"
    return TagTable(
        key=f"{voice}:{label}", voice=voice, model=label, docs=(),
        cells={tag: _dropped(f"no tag table documented for {voice} model {label}")
               for tag in NEUTRAL_TAGS})


def _elevenlabs_table(model):
    """ElevenLabs table by model: v3/v4 models get the audio-tag table; the v2 family
    (Multilingual v2, Flash v2, Flash v2.5) gets breaks only; any other model no tags."""
    name = model.strip().lower()
    if re.search(r"v[34]\b|v[34]_|_v[34]$|eleven[_-]?v[34]", name):
        return _ELEVENLABS_V3V4
    if "v2" in name:
        return _ELEVENLABS_V2
    return _no_tags_table("elevenlabs", model)


def table_for(voice, model=""):
    """The tag table for a voice slot name and model. A model the docs do not cover gets a
    table with every tag dropped, so an unsupported tag never reaches that voice."""
    name = (voice or "").strip().lower()
    if name not in VOICE_TABLES:
        from voice import providers  # lazy: providers imports this module's siblings
        if name in providers.LOCAL_TTS:
            # A local voice with no documented tag table: every tag is dropped, so no tag
            # reaches it (orpheus has its own table above).
            return _no_tags_table(name, model)
        raise ValueError(f"unknown voice {name!r}: no tag table")
    if name == "elevenlabs":
        return _elevenlabs_table(model or "eleven_flash_v2_5")
    key = VOICE_TABLES[name]
    if name == "inworld":
        return TABLES[key] if (model or "inworld-tts-2").strip().lower().startswith("inworld-tts-2") \
            else _no_tags_table(name, model)
    if name == "cartesia":
        return TABLES[key] if (model or "sonic-3.6").strip().lower().startswith("sonic-3") \
            else _no_tags_table(name, model)
    return TABLES[key]


def active_table(voice=None):
    """The table for the voice a call is sending to (TTS_PROVIDER and its model setting), or
    for `voice` when given (the traffic dial's pick for this call). A Kokoro call that failed
    over to ElevenLabs translates for ElevenLabs."""
    from voice import providers  # lazy: voice/providers.py imports this module
    name = (voice or providers.tts_provider()).lower()
    if providers._fallback["tts"] and name == "kokoro":
        name = "elevenlabs"
    model = ""
    if name == "elevenlabs":
        model = providers._setting("ELEVENLABS_TTS_MODEL", providers.ELEVENLABS_TTS_MODEL)
    elif name == "inworld":
        model = providers._setting("INWORLD_MODEL", providers.INWORLD_TTS_MODEL)
    elif name == "cartesia":
        model = providers._setting("CARTESIA_MODEL", providers.CARTESIA_TTS_MODEL)
    return table_for(name, model)


# ---------- Settings ----------

def tags_enabled():
    """TTS_TAGS_ENABLED: off unless set to on/1/true/yes. A bad value names the setting only."""
    raw = os.environ.get(ENABLED_SETTING, "").strip().lower()
    if raw not in SWITCH_VALUES:
        raise ValueError(f"{ENABLED_SETTING} must be on or off")
    return SWITCH_VALUES[raw]


def max_tags_per_reply():
    """TTS_TAGS_MAX_PER_REPLY: the cap told to the brain (default 2, 1 to MAX_CAP)."""
    raw = os.environ.get(CAP_SETTING, "").strip()
    if not raw:
        return DEFAULT_CAP
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{CAP_SETTING} must be a whole number from 1 to {MAX_CAP}") from None
    if not 1 <= value <= MAX_CAP:
        raise ValueError(f"{CAP_SETTING} must be a whole number from 1 to {MAX_CAP}")
    return value


# ---------- Translation ----------

def _tidy(text):
    """Collapse the spacing a replaced or dropped tag leaves behind, like voice/style.py."""
    text = re.sub(r"\s+([.,!?;:])", r"\1", text)
    text = re.sub(r",\s*,+", ",", text)
    text = re.sub(r",\s*\.", ".", text)
    text = re.sub(r"\.\s*,", ".", text)
    text = re.sub(r"^[.,]\s*", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _neutral(match):
    return re.sub(r"\s+", " ", match.group(1).strip().lower())


def neutral_tags_in(text):
    """The neutral tags in a reply, lower case, in the order written (for checks)."""
    return [_neutral(match) for match in _TAG.finditer(text)]


def translate(text, table=None):
    """Neutral tags -> the table's markup; a tag the table does not support is dropped.
    Text with no neutral tag comes back exactly as it came, so with TTS_TAGS_ENABLED off
    (the default) the text sent is byte-identical to today."""
    if not _TAG.search(text):
        return text
    table = table or active_table()

    def replace(match):
        markup = table.cell(_neutral(match)).translation
        return " " if markup is None else f" {markup} "

    return _tidy(_TAG.sub(replace, text))


# ---------- The brain's prompt block ----------

def prompt_block(table=None, cap=None, enabled=None):
    """The tag block for the brain's system prompt, or "" when it must not be sent.

    Sent only when TTS_TAGS_ENABLED is on AND the active voice's table has sounds. Names
    only the neutral tags that voice supports (never a provider's syntax), the cap per
    reply, and when to use each. With the switch off the prompt is exactly as it is today.
    `enabled` (a bool) is the traffic dial's per-call tags switch; None reads the setting."""
    if enabled is None:
        enabled = tags_enabled()
    if not enabled:
        return ""
    table = table or active_table()
    if not table.has_sounds:
        return ""
    cap = max_tags_per_reply() if cap is None else cap
    allowed = table.supported
    uses = "; ".join(f"[{tag}] {WHEN[tag]}" for tag in allowed)
    return (f"Spoken tags: you may use at most {cap} of these in one reply, only where they "
            f"fit: {uses}. Use only these bracketed tag names, never any other bracketed "
            "word, and most replies need none.")
