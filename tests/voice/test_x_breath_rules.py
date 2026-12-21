"""Breath rules: neutral breath marks placed by settings-driven rules (staged plan, "Breath
rules": breaths by group size, line breaks, long sentences and stories).

All offline and deterministic: no network, no key. The 20 sample replies are made up
(tests/voice/fixtures/breath_sample_replies.json), with a 'keep' list of names, numbers,
medicine names and existing bracketed tags a breath must never fall inside.

What this proves:
- with TTS_BREATHS_ENABLED off (the default) nothing changes: place() returns the text as it
  came and the speech step is byte-identical to today for every voice;
- on 20 sample replies with the default rules, every breath falls at a group boundary (a line
  break, before a long sentence, before a story, or after at least words-per-group words) and
  never inside a name, number, medicine name or existing tag;
- the cap per reply holds, a story gets the deeper mark once, and the gentlest mark the voice
  supports is used (Inworld [breathe] only; ElevenLabs v3/v4 [exhales] for both);
- a voice with no breath tag (Kokoro, ElevenLabs v2, Cartesia, Orpheus) gets no marks at all;
- each setting moves the marks the way its plain-language comment says, and a bad value names
  the setting only.
"""
import asyncio
import json
import pathlib
import re

import pytest

from voice import breaths, pipeline, providers, tags

ROOT = pathlib.Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/voice/fixtures/breath_sample_replies.json"
INWORLD = tags.TABLES["inworld-tts-2"]
V3 = tags.TABLES["elevenlabs-v3v4"]

SETTINGS = ("TTS_PROVIDER", "TTS_TAGS_ENABLED", "TTS_TAGS_MAX_PER_REPLY",
            "TTS_BREATHS_ENABLED", "TTS_BREATHS_WORDS_PER_GROUP", "TTS_BREATHS_LINE_BREAKS",
            "TTS_BREATHS_LONG_SENTENCE", "TTS_BREATHS_DEEP_BEFORE_STORY",
            "TTS_BREATHS_MAX_PER_REPLY", "SPEAKING_STYLE", "ELEVENLABS_TTS_MODEL",
            "INWORLD_MODEL", "CARTESIA_MODEL", "INWORLD_VOICE", "CARTESIA_VOICE_ID",
            "ELEVENLABS_VOICE_ID", "ELEVENLABS_PAUSE_STYLE", "ELEVENLABS_BREAK_S",
            "ELEVENLABS_LONG_BREAK_S")


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for name in SETTINGS + (providers.ELEVENLABS_KEY_NAME, providers.INWORLD_KEY_NAME,
                            providers.CARTESIA_KEY_NAME):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setitem(providers._fallback, "tts", False)
    monkeypatch.setitem(providers._fallback, "stt", False)


def samples():
    return json.loads(FIXTURE.read_text())["replies"]


RULES = breaths.BreathRules(enabled=True)  # the defaults with the switch on


# ---------- Reading the placed text (a checker that does not reuse breaths internals) ----------

MARK_RE = re.compile(r"\[(deep breath|breath)\]")


def parse(placed):
    """(text with the placed marks removed, [(index in that text, mark kind)]). Each placed
    mark is ' [kind] ' in a gap or '[kind] ' at the very start."""
    marks, out, i = [], [], 0
    while i < len(placed):
        match = MARK_RE.match(placed, i)
        if match and (i == 0 or placed[i - 1] == " "):
            if i > 0 and out and out[-1] == " ":
                out.pop()
                marks.append((len(out), match.group(1)))
                out.append(" ")  # the gap the mark stands in becomes one space
            else:
                marks.append((len(out), match.group(1)))
            i = match.end()
            if i < len(placed) and placed[i] == " ":
                i += 1
        else:
            out.append(placed[i])
            i += 1
    return "".join(out), marks


def words(text):
    return len(re.findall(r"[A-Za-z0-9]", text))


ABBREV = {"dr.", "mr.", "mrs.", "ms.", "st.", "mt.", "rev.", "prof.", "a.m.", "p.m.", "vs.",
          "etc."}


def sentence_ends(text):
    """Index just past each sentence end in text, skipping abbreviations and decimals."""
    ends = []
    for match in re.finditer(r"[.!?…]", text):
        before = text[:match.start() + 1]
        token = before.rsplit(None, 1)[-1] if before.split() else ""
        low = token.lower().lstrip("\"'“”‘’(")
        if low in ABBREV or re.fullmatch(r"(?:[a-z]\.)+", low):
            continue
        if low.endswith(".") and len(low) > 1 and low[-2].isdigit():
            continue
        ends.append(match.end())
    return ends


def ends_sentence(text):
    stripped = text.rstrip()
    ends = sentence_ends(stripped)
    return bool(ends) and re.fullmatch(r"[\"'”’)\]]*", stripped[ends[-1]:]) is not None


def sentence_words(text):
    """Words in the first sentence of text."""
    ends = sentence_ends(text)
    return words(text[:ends[0]] if ends else text)


def boundary_kind(original, stripped, marks, pos, rules):
    """Why a breath at pos (in stripped text) is a group boundary, or None if it is not."""
    if original[pos] == "\n":
        return "line break"
    left, right = stripped[:pos].rstrip(), stripped[pos:].lstrip()
    # words since the last sentence end (or the previous mark)
    tail = left
    for end in sentence_ends(left):
        tail = left[end:]
    since = 0 if ends_sentence(left) else words(tail)
    opening = right.lower().lstrip("\"'“”‘’")
    if since == 0 and any(opening.startswith(cue) for cue in breaths.STORY_OPENERS):
        return "story"
    if since == 0 and sentence_words(right) > breaths.LONG_SENTENCE_WORDS:
        return "long sentence"
    if since >= rules.words_per_group:
        return "group"
    return None


# ---------- The switch is off by default: nothing changes ----------

def test_breaths_switch_is_off_by_default_and_reads_on_off(monkeypatch):
    assert breaths.breaths_enabled() is False
    assert breaths.rules_from_env() == breaths.BreathRules()
    for value in ("", "off", "OFF", "0", "false", "no"):
        monkeypatch.setenv("TTS_BREATHS_ENABLED", value)
        assert breaths.breaths_enabled() is False, value
    for value in ("on", "ON", "1", "true", "yes"):
        monkeypatch.setenv("TTS_BREATHS_ENABLED", value)
        assert breaths.breaths_enabled() is True, value


def test_a_bad_breaths_switch_names_the_setting_only(monkeypatch):
    monkeypatch.setenv("TTS_BREATHS_ENABLED", "sometimes")
    with pytest.raises(ValueError, match="TTS_BREATHS_ENABLED") as caught:
        breaths.breaths_enabled()
    assert "sometimes" not in str(caught.value)


def test_off_returns_every_sample_reply_exactly_as_it_came():
    for item in samples():
        for rules in (breaths.BreathRules(), breaths.BreathRules(enabled=False,
                                                                 words_per_group=5)):
            assert breaths.place(item["reply"], table=INWORLD, rules=rules) == item["reply"]


def transform(text, monkeypatch, provider, model=""):
    monkeypatch.setenv("TTS_PROVIDER", provider)
    if model:
        monkeypatch.setenv("ELEVENLABS_TTS_MODEL", model)
    return asyncio.run(providers._speech_transform(text, "sentence"))


def test_switch_off_sends_exactly_todays_text(monkeypatch):
    text = "Oh [sigh], that's heavy [long pause] I'm here [breath]."
    _, long_s = providers.break_times()
    assert transform(text, monkeypatch, "elevenlabs") == (
        f"Oh [sigh], that's heavy <break time=\"{long_s:.1f}s\" /> I'm here [breath].")
    assert transform(text, monkeypatch, "inworld") == "Oh [sigh], that's heavy I'm here [breath]."
    assert transform(text, monkeypatch, "kokoro") == (
        "Oh [sigh], that's heavy. I'm here [breath].")
    assert transform(text, monkeypatch, "cartesia") == (
        "Oh [sigh], that's heavy I'm here [breath].")
    for item in samples():
        for provider in ("inworld", "elevenlabs", "kokoro", "cartesia"):
            monkeypatch.delenv("TTS_BREATHS_ENABLED", raising=False)
            off = transform(item["reply"], monkeypatch, provider)
            for value in ("off", "0", "false"):
                monkeypatch.setenv("TTS_BREATHS_ENABLED", value)
                assert transform(item["reply"], monkeypatch, provider) == off, item["id"]


def test_breath_switch_off_leaves_the_brain_prompt_alone(monkeypatch):
    seen = {}

    async def fake(**kwargs):
        seen.update(kwargs)
        message = type("M", (), {"content": "Hello."})
        return type("R", (), {"choices": [type("C", (), {"message": message})]})

    monkeypatch.setattr(pipeline.litellm, "acompletion", fake)
    monkeypatch.setattr(pipeline, "_pace", pipeline.Pace())
    monkeypatch.setenv("TEST_BRAIN_KEY", "not-a-real-key")
    monkeypatch.setenv("TTS_PROVIDER", "inworld")
    brain = pipeline.Brain(None, "TEST_BRAIN_KEY")
    asyncio.run(brain._write([{"role": "user", "content": "Hi."}]))
    off = seen["messages"][0]["content"]
    monkeypatch.setenv("TTS_BREATHS_ENABLED", "on")
    asyncio.run(brain._write([{"role": "user", "content": "Hi."}]))
    assert seen["messages"][0]["content"] == off == pipeline.PROMPT


# ---------- The settings and their defaults ----------

def test_settings_defaults_and_overrides(monkeypatch):
    rules = breaths.rules_from_env()
    assert rules == breaths.BreathRules(
        enabled=False, words_per_group=12, line_breaks=True, long_sentence=True,
        deep_before_story=True, max_per_reply=3)
    monkeypatch.setenv("TTS_BREATHS_ENABLED", "on")
    monkeypatch.setenv("TTS_BREATHS_WORDS_PER_GROUP", "10")
    monkeypatch.setenv("TTS_BREATHS_LINE_BREAKS", "off")
    monkeypatch.setenv("TTS_BREATHS_LONG_SENTENCE", "off")
    monkeypatch.setenv("TTS_BREATHS_DEEP_BEFORE_STORY", "off")
    monkeypatch.setenv("TTS_BREATHS_MAX_PER_REPLY", "1")
    assert breaths.rules_from_env() == breaths.BreathRules(
        enabled=True, words_per_group=10, line_breaks=False, long_sentence=False,
        deep_before_story=False, max_per_reply=1)


@pytest.mark.parametrize("name,bad", [
    ("TTS_BREATHS_WORDS_PER_GROUP", "4"), ("TTS_BREATHS_WORDS_PER_GROUP", "31"),
    ("TTS_BREATHS_WORDS_PER_GROUP", "twelve"), ("TTS_BREATHS_MAX_PER_REPLY", "0"),
    ("TTS_BREATHS_MAX_PER_REPLY", "7"), ("TTS_BREATHS_LINE_BREAKS", "sometimes"),
    ("TTS_BREATHS_LONG_SENTENCE", "2"), ("TTS_BREATHS_DEEP_BEFORE_STORY", "maybe"),
])
def test_a_bad_value_names_the_setting_only(monkeypatch, name, bad):
    monkeypatch.setenv(name, bad)
    with pytest.raises(ValueError, match=name) as caught:
        breaths.rules_from_env()
    assert bad not in str(caught.value)


# ---------- The 20 sample replies ----------

def test_20_sample_replies_have_the_coverage_the_check_needs():
    items = samples()
    assert len(items) == 20
    text = " ".join(item["reply"] for item in items)
    assert "Dr. Patel" in text and "$1,200" in text and "lisinopril 10 mg" in text
    assert "vitamin D3" in text and "fish oil" in text and "St. Mary's" in text
    assert "\n" in text
    assert sum(1 for item in items if item.get("story")) >= 3
    assert sum(1 for item in items if item["keep"]) >= 15


@pytest.mark.parametrize("table", [INWORLD, V3], ids=["inworld", "elevenlabs-v3"])
def test_20_sample_replies_breaths_fall_only_at_group_boundaries(table):
    rules = RULES
    for item in samples():
        placed = breaths.place(item["reply"], table=table, rules=rules)
        stripped, marks = parse(placed)
        # nothing but the placed marks changed; line breaks a breath stands on become spaces
        expected = "".join(" " if (i in {p for p, _ in marks} and ch == "\n") else ch
                           for i, ch in enumerate(item["reply"]))
        assert stripped == expected, item["id"]
        assert len(marks) <= rules.max_per_reply, item["id"]
        assert not re.search(r"\[(breath|deep breath)\]\s*\[(breath|deep breath)\]", placed)
        for pos, kind in marks:
            why = boundary_kind(item["reply"], stripped, marks, pos, rules)
            assert why is not None, (item["id"], placed, pos)
        # a breath is never placed right next to an existing bracketed tag
        for tag in re.findall(r"\[[^\]]*\]", item["reply"]):
            if tag in ("[breath]", "[deep breath]"):
                continue
            assert placed.count(tag) == 1, (item["id"], tag)
            at = placed.index(tag)
            around = placed[max(0, at - 14):at + len(tag) + 14]
            assert not re.search(r"\[(breath|deep breath)\]\s*" + re.escape(tag), around)
            assert not re.search(re.escape(tag) + r"\s*\[(breath|deep breath)\]", around)


@pytest.mark.parametrize("table", [INWORLD, V3], ids=["inworld", "elevenlabs-v3"])
def test_20_sample_replies_breaths_never_fall_inside_a_name_number_or_medicine(table):
    for item in samples():
        placed = breaths.place(item["reply"], table=table, rules=RULES)
        for phrase in item["keep"]:
            assert phrase in item["reply"]
            assert phrase in placed, (item["id"], phrase, placed)
        # no mark is ever dropped inside a bracketed tag or a word
        assert not re.search(r"\[[^\]]*\[(breath|deep breath)\]", placed)


def test_20_sample_replies_with_the_switch_on_through_the_env(monkeypatch):
    monkeypatch.setenv("TTS_BREATHS_ENABLED", "on")
    for item in samples():
        placed = breaths.place(item["reply"], table=INWORLD)
        assert placed == breaths.place(item["reply"], table=INWORLD, rules=RULES), item["id"]


def test_the_sample_replies_are_sparing_with_breaths():
    """The measured Inworld finding: a tag slows the whole sentence, so most replies get
    none or one, and no reply gets more than the cap."""
    counts = [len(parse(breaths.place(item["reply"], table=INWORLD, rules=RULES))[1])
              for item in samples()]
    assert max(counts) <= RULES.max_per_reply
    assert sum(1 for n in counts if n == 0) >= 5  # short replies get none
    assert sum(counts) <= 40  # at most two on average


# ---------- The four rules in detail ----------

def test_group_size_moves_the_breath_and_prefers_punctuation():
    text = ("You took your pills with breakfast this morning and then you went for a walk, "
            "and you stopped to talk with the neighbor.")
    placed_12 = breaths.place(text, table=INWORLD,
                              rules=breaths.BreathRules(True, long_sentence=False))
    assert placed_12 == ("You took your pills with breakfast this morning and then you went "
                         "for a walk, [breath] and you stopped to talk with the neighbor.")
    placed_5 = breaths.place(text, table=INWORLD,
                             rules=breaths.BreathRules(True, words_per_group=5,
                                                       long_sentence=False))
    assert placed_5.count("[breath]") == 3
    assert placed_5 != placed_12


def test_line_breaks_count_only_when_switched_on():
    text = "Hello there,\nHow are you feeling today?\nDid you sleep well?"
    on = breaths.place(text, table=INWORLD, rules=breaths.BreathRules(True))
    assert on == "Hello there, [breath] How are you feeling today? [breath] Did you sleep well?"
    off = breaths.place(text, table=INWORLD,
                        rules=breaths.BreathRules(True, line_breaks=False))
    assert off == text


def test_a_breath_goes_before_a_long_sentence_only_when_switched_on():
    long_sentence = ("I was thinking about how much you enjoy sitting on the porch in the "
                     "morning and watching the birds at the feeder and waving to the "
                     "neighbors.")
    on = breaths.place(long_sentence, table=INWORLD, rules=breaths.BreathRules(True))
    assert on.startswith("[breath] I was thinking")
    off = breaths.place(long_sentence, table=INWORLD,
                        rules=breaths.BreathRules(True, long_sentence=False))
    assert not off.startswith("[breath]")
    short = "I was thinking about you today."
    assert breaths.place(short, table=INWORLD, rules=breaths.BreathRules(True)) == short


def test_a_story_gets_the_deeper_mark_once_and_the_gentlest_mark_the_voice_supports():
    story = ("I remember when you were young and you used to walk to the corner store with "
             "your sister, and you would buy a small bag of candy and share it on the way home.")
    later = (" I remember the day you brought home the puppy and the whole house was loud "
             "and happy and nobody slept that night because he cried by the door.")
    inworld = breaths.place(story, table=INWORLD, rules=RULES)
    assert inworld.startswith("[breath] I remember")  # Inworld has no deep-breath tag
    v3 = breaths.place(story + later, table=V3, rules=RULES)
    assert v3.startswith("[deep breath] I remember")
    assert v3.count("[deep breath]") == 1  # once per reply
    no_deep = breaths.place(story, table=V3, rules=breaths.BreathRules(True, deep_before_story=False))
    assert not no_deep.startswith("[deep breath]")
    plain = "Good morning, Mary. How are you today?"
    assert breaths.place(plain, table=V3, rules=RULES) == plain


def test_the_cap_keeps_the_story_breath_first():
    story = ("I remember when you were young and you used to walk to the corner store with "
             "your sister, and you would buy a small bag of candy and share it on the way "
             "home, and then you would sit on the porch steps and count the cars until it "
             "got dark.")
    one = breaths.place(story, table=INWORLD, rules=breaths.BreathRules(True, max_per_reply=1))
    assert one.count("[breath]") == 1 and one.startswith("[breath] I remember")
    three = breaths.place(story, table=INWORLD, rules=RULES)
    assert three.count("[breath]") == 3


# ---------- Names, numbers, medicine names and existing tags ----------

@pytest.mark.parametrize("text,keep", [
    ("Dr. Patel said to call St. Mary's hospital about the bill for Mary Ann.", ["Dr. Patel",
                                                                                 "St. Mary's",
                                                                                 "Mary Ann"]),
    ("Your reading was 120 over 80 at 10:30 a.m. and your sugar was 142 mg/dL after lunch.",
     ["120 over 80", "10:30 a.m.", "142 mg/dL"]),
    ("The bill came to $1,200.50 and the pharmacy number is 555-1234.", ["$1,200.50",
                                                                          "555-1234"]),
    ("Take your lisinopril 10 mg and your vitamin D3 and your fish oil with breakfast.",
     ["lisinopril 10 mg", "vitamin D3", "fish oil"]),
    ("The glucophage 850 mg and the blood thinner and the omega-3 capsule are on the counter.",
     ["glucophage 850 mg", "blood thinner", "omega-3"]),
    ("She is twenty-two and walks for four hours and twenty minutes every single day of the "
     "week.", ["twenty-two", "four hours", "twenty minutes"]),
    ("I see, you're looking for your glasses. [short pause] Shall we try to find them "
     "together?", ["[short pause]"]),
])
def test_never_inside_a_name_number_medicine_or_tag_even_at_the_smallest_group(text, keep):
    rules = breaths.BreathRules(True, words_per_group=5, max_per_reply=6)
    placed = breaths.place(text, table=INWORLD, rules=rules)
    assert "[breath]" in placed
    for phrase in keep:
        assert phrase in placed, (phrase, placed)


def test_no_breath_goes_inside_an_existing_tag_even_when_it_sits_at_a_group_edge():
    text = "I see, you're looking for your glasses and your keys. [short pause] Shall we look?"
    rules = breaths.BreathRules(True, words_per_group=5, max_per_reply=6)
    placed = breaths.place(text, table=INWORLD, rules=rules)
    assert "[short pause]" in placed
    assert "[short pause] [breath]" not in placed
    assert "[breath] [short pause]" not in placed


def test_a_voice_with_no_breath_tag_gets_no_marks_at_all():
    text = ("You took your pills with breakfast this morning and then you went for a walk "
            "around the block, and you stopped to talk with the neighbor.\nHello there.")
    for key in ("kokoro", "elevenlabs-v2", "sonic-3.6", "orpheus"):
        assert breaths.place(text, table=tags.TABLES[key], rules=RULES) == text, key


def test_marks_become_the_voices_own_markup_and_nothing_else():
    text = ("I remember when you were young and you used to walk to the corner store with "
            "your sister, and you would buy a small bag of candy and share it on the way home.")
    inworld = tags.translate(breaths.place(text, table=INWORLD, rules=RULES), table=INWORLD)
    assert "[takes a breath in]" in inworld and "[breath]" not in inworld
    v3 = tags.translate(breaths.place(text, table=V3, rules=RULES), table=V3)
    assert "[exhales]" in v3 and "[deep breath]" not in v3 and "[breath]" not in v3
    dia = tags.translate(breaths.place(text, table=tags.TABLES["dia"], rules=RULES),
                         table=tags.TABLES["dia"])
    assert "(inhales)" in dia and "[breath]" not in dia


# ---------- Just before sending: the speech transform with breaths on ----------

def test_breaths_on_places_marks_and_translates_them_just_before_sending(monkeypatch):
    monkeypatch.setenv("TTS_BREATHS_ENABLED", "on")
    text = ("You took your pills with breakfast this morning and then you went for a walk, "
            "and you stopped to talk with the neighbor.")
    monkeypatch.setenv("TTS_BREATHS_LONG_SENTENCE", "off")  # 24 words: keep the long-sentence rule out
    assert transform(text, monkeypatch, "inworld") == (
        "You took your pills with breakfast this morning and then you went for a walk, "
        "[takes a breath in] and you stopped to talk with the neighbor.")
    assert transform(text, monkeypatch, "elevenlabs", "eleven_v3") == (
        "You took your pills with breakfast this morning and then you went for a walk, "
        "[exhales] and you stopped to talk with the neighbor.")
    for provider in ("kokoro", "cartesia"):
        assert transform(text, monkeypatch, provider) == text, provider
    monkeypatch.delenv("ELEVENLABS_TTS_MODEL", raising=False)
    assert transform(text, monkeypatch, "elevenlabs") == text  # v2 has no breath tag


def test_breaths_on_with_a_neutral_tag_in_the_text_never_sends_a_literal_bracket_tag(monkeypatch):
    monkeypatch.setenv("TTS_BREATHS_ENABLED", "on")
    text = "I see, you're looking for your glasses. [short pause] Shall we look together?"
    assert transform(text, monkeypatch, "inworld") == (
        'I see, you\'re looking for your glasses. <break time="400ms" /> Shall we look together?')
    assert "[short pause]" not in transform(text, monkeypatch, "elevenlabs")
