"""Breath rules, second ear pass: placement rules from JM's listen (2026-12-21).

JM heard the first Inworld Kelsey clips (bench/breath-placement/) and asked for:
  - no breath right after a short conjunction ("and", "but", "or", "so"): a breath after
    "and" split the tomato story oddly;
  - no breath right before a time or day phrase ("before Friday", "on Monday",
    "in the morning"): a breath between "before" and "Friday" sounded awkward;
  - a number time ("at three", "at two o'clock", "at 3", "at three o'clock", "around 4 PM")
    is protected the same way as a named time: no breath inside it or right before it
    (TEST-CHANGE 2026-12-21 on the locked test_x_breath_apostrophes.py line-7 test).
These checks pin the new rules, offline and deterministic (no network, no key), and that the
old promises still hold: never inside a name, number or medicine name; the switch is off by
default; the markup the voice receives is the Inworld breath markup ([takes a breath in] since
breath markup 06, 2026-12-21).

tests/voice/test_x_breath_rules.py stays untouched; test_x_breath_apostrophes.py changed only
under its TEST-CHANGE heading; this file is unlocked.
"""
import json
import pathlib
import re

import pytest

from voice import breaths, tags

ROOT = pathlib.Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/voice/fixtures/breath_sample_replies.json"
INWORLD = tags.TABLES["inworld-tts-2"]
CURLY = "\u2019"
MARK_RE = re.compile(r"\[(?:deep breath|breath)\]")

LINE_7 = "Did you get a chance to take your afternoon pills at two o\u2019clock?"
LINE_9 = ("Something lovely happened this morning. The neighbour down the street has been "
          "growing tomatoes all summer, and today she set a basket of them out on her front "
          "step, with a little sign that said help yourself. A man walking his dog took just "
          "one, and she waved at him from the window like they\u2019d known each other for "
          "years.")
PROTECTED = ("Your daughter Linda said she\u2019ll call you on Sunday around 4 PM. "
             "Dr. Patel\u2019s office also rang this morning to say your lisinopril 10 mg "
             "refill is ready, so you can pick it up any time before Friday.")


def rules(**kw):
    kw.setdefault("enabled", True)
    return breaths.BreathRules(**kw)


def small(**kw):
    """A breath at almost every safe gap, so a forbidden gap would show up if it were used."""
    kw.setdefault("words_per_group", 5)
    kw.setdefault("max_per_reply", 6)
    return rules(**kw)


def marks_after(placed, word):
    """True if a breath mark stands right after `word` (any case, any trailing punctuation)."""
    return re.search(rf"\b{re.escape(word)}\b[,.;:!?]?\s*\[(?:deep breath|breath)\]",
                     placed, re.IGNORECASE) is not None


def marks_before(placed, word):
    """True if a breath mark stands right before `word`."""
    return re.search(rf"\[(?:deep breath|breath)\]\s+{re.escape(word)}\b", placed) is not None


# ---------- Never right after a short conjunction ----------

@pytest.mark.parametrize("conj", ["and", "but", "or", "so"])
def test_no_breath_is_ever_placed_right_after_a_short_conjunction(conj):
    text = (f"The neighbour came over {conj} brought a pie for the family and stayed for "
            f"tea and told stories about the old days.")
    for w in range(breaths.MIN_WORDS_PER_GROUP, breaths.MAX_WORDS_PER_GROUP + 1):
        placed = breaths.place(text, INWORLD, small(words_per_group=w))
        assert not marks_after(placed, conj), (conj, w, placed)


def test_the_conjunction_rule_moves_the_breath_off_and_in_the_tomato_story():
    placed = breaths.place(LINE_9, INWORLD, rules())
    assert not marks_after(placed, "and")
    assert placed.count("[breath]") == 3
    assert "morning. [breath] The neighbour" in placed
    assert "yourself. [breath] A man" in placed


def test_capitalised_conjunction_after_a_full_stop_is_not_breathed_after():
    text = "We sat down. And then the phone rang. But nobody answered it."
    placed = breaths.place(text, INWORLD, small())
    assert not marks_after(placed, "And")
    assert not marks_after(placed, "But")


def test_a_breath_just_before_and_is_still_fine_and_preferred():
    text = ("You took your pills with breakfast this morning and then you went for a walk, "
            "and you stopped to talk with the neighbor.")
    placed = breaths.place(text, INWORLD, rules(long_sentence=False))
    assert placed.endswith("went for a walk, [breath] and you stopped to talk with the neighbor.")
    assert not marks_after(placed, "and")


# ---------- Never inside or right before a time or day phrase ----------

@pytest.mark.parametrize("phrase", [
    "before Friday", "on Monday", "in the morning", "next Tuesday", "until evening",
    "after Sunday", "from June", "by noon", "on Monday morning", "around midnight",
    "this afternoon", "since yesterday",
])
def test_no_breath_is_ever_placed_inside_a_time_or_day_phrase(phrase):
    text = f"We will talk about the pills {phrase} and the nurse can call the day after."
    for w in range(breaths.MIN_WORDS_PER_GROUP, breaths.MAX_WORDS_PER_GROUP + 1):
        placed = breaths.place(text, INWORLD, small(words_per_group=w))
        assert phrase in placed, (phrase, w, placed)
        head = phrase.split()[0]
        assert not marks_after(placed, head), (phrase, w, placed)


def test_no_breath_is_placed_right_before_a_time_or_day_phrase():
    # "She'll be here at three [breath] on Monday" is the awkward gap before the phrase.
    text = "She'll be here at three on Monday and we can go together."
    for w in range(breaths.MIN_WORDS_PER_GROUP, breaths.MAX_WORDS_PER_GROUP + 1):
        placed = breaths.place(text, INWORLD, small(words_per_group=w))
        assert "on Monday" in placed
        assert not marks_before(placed, "on"), (w, placed)


@pytest.mark.parametrize("phrase", [
    "at three", "at two o\u2019clock", "at 3", "at three o\u2019clock", "around 4 PM",
    "by six", "before seven", "until five",
])
def test_no_breath_is_ever_placed_inside_or_right_before_a_number_time(phrase):
    text = f"The nurse will come {phrase} and she can bring the papers for you to sign."
    head = phrase.split()[0]
    for w in range(breaths.MIN_WORDS_PER_GROUP, breaths.MAX_WORDS_PER_GROUP + 1):
        placed = breaths.place(text, INWORLD, small(words_per_group=w))
        assert phrase in placed, (phrase, w, placed)
        assert not marks_after(placed, head), (phrase, w, placed)
        assert not marks_before(placed, head), (phrase, w, placed)


def test_no_breath_is_placed_right_before_a_number_time():
    # "She'll be here [breath] at three" is the awkward gap right before the time phrase.
    text = "She'll be here at three and we can go together."
    for w in range(breaths.MIN_WORDS_PER_GROUP, breaths.MAX_WORDS_PER_GROUP + 1):
        placed = breaths.place(text, INWORLD, small(words_per_group=w))
        assert "at three" in placed, (w, placed)
        assert not marks_before(placed, "at"), (w, placed)


def test_a_plain_at_phrase_is_not_over_protected():
    # "at the table" is not a time phrase: the sentence still gets breaths.
    text = "We sat at the table and talked about the old neighbours on the street."
    placed = breaths.place(text, INWORLD, small())
    assert "[breath]" in placed
    assert "at the table" in placed


def test_the_protected_sample_no_longer_breathes_after_before_friday():
    placed = breaths.place(PROTECTED, INWORLD, rules())
    assert "before Friday." in placed
    assert not marks_after(placed, "before")
    assert "lisinopril 10 mg [breath] refill" in placed  # the one breath that was fine stays
    assert placed.count("[breath]") == 1


def test_a_word_that_is_not_a_time_word_is_not_over_protected():
    # "on the porch" and "for lunch" are not time phrases: the sentence still gets breaths.
    text = ("We sat on the porch for lunch and watched the birds and talked about the old "
            "neighbours on the street.")
    placed = breaths.place(text, INWORLD, small())
    assert "[breath]" in placed
    assert "on the porch" in placed


# ---------- The old promises still hold with the new rules on ----------

def test_the_old_protections_hold_on_the_protected_sample():
    placed = breaths.place(PROTECTED, INWORLD, rules())
    for keep in ("Your daughter Linda", "Dr. Patel\u2019s", "lisinopril 10 mg", "4 PM"):
        assert keep in placed


def test_line_7_with_the_curly_apostrophe_still_gets_no_breath():
    assert breaths.place(LINE_7, INWORLD, rules()) == LINE_7
    for w in range(breaths.MIN_WORDS_PER_GROUP, breaths.MAX_WORDS_PER_GROUP + 1):
        placed = breaths.place(LINE_7, INWORLD, small(words_per_group=w))
        assert "two o\u2019clock" in placed, (w, placed)


def test_20_sample_replies_still_never_split_a_keep_phrase_or_follow_a_conjunction():
    items = json.loads(FIXTURE.read_text())["replies"]
    for item in items:
        placed = breaths.place(item["reply"], INWORLD, rules())
        for phrase in item["keep"]:
            assert phrase in placed, (item["id"], phrase, placed)
        for conj in ("and", "but", "or", "so"):
            assert not marks_after(placed, conj), (item["id"], conj, placed)
        assert len(MARK_RE.findall(placed)) <= rules().max_per_reply, item["id"]


def test_switch_off_and_voiceless_tables_are_unchanged():
    for item in json.loads(FIXTURE.read_text())["replies"]:
        assert breaths.place(item["reply"], INWORLD, breaths.BreathRules()) == item["reply"]
    for key in ("kokoro", "sonic-3.6", "elevenlabs-v2"):
        assert breaths.place(LINE_9, tags.TABLES[key], rules()) == LINE_9, key


def test_the_markup_sent_to_inworld_is_still_a_breath_in():
    sent = tags.translate(breaths.place(LINE_9, INWORLD, rules()), table=INWORLD)
    assert sent.count("[takes a breath in]") == 3
    assert "[breath]" not in sent
    assert not marks_after(sent, "and")
