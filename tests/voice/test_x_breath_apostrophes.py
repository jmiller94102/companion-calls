"""Breath rules: a curly apostrophe (’) protects a unit exactly like a straight one (').

The companion's replies are written with curly apostrophes, so line 7 of the bench lines
("... at two o’clock?") reached the breath rules as "two o’clock" with ’ and was not read
as a number with its unit: with the default group size a breath landed inside the word,
"two [breath] o’clock". These checks pin, all offline and deterministic (no network, no key):
  - with curly and straight apostrophes the placed text is the same for every group size;
  - "two o’clock" is one protected unit with either apostrophe, so no breath falls inside it;
  - "at two o’clock" is a protected number-time phrase (TEST-CHANGE 2026-12-21, number times
    like named times): no breath inside it or right before it;
  - other curly-apostrophe words ("I’m", "don’t") are not over-protected: the marks are the
    same as with straight apostrophes;
  - the other curly apostrophe forms (‘ and ʼ) count as straight ones too;
  - with the switch off the text comes back unchanged.
"""
import re

import pytest

from voice import breaths, tags

INWORLD = tags.TABLES["inworld-tts-2"]
CURLY = "\u2019"  # ’, the one the companion's text uses
LINE_7_STRAIGHT = "Did you get a chance to take your afternoon pills at two o'clock?"
LINE_7_CURLY = LINE_7_STRAIGHT.replace("'", CURLY)
MARK_RE = re.compile(r"\[(?:deep breath|breath)\]")


def rules(words_per_group=breaths.DEFAULT_WORDS_PER_GROUP, enabled=True, **kw):
    return breaths.BreathRules(enabled=enabled, words_per_group=words_per_group, **kw)


def straight(placed):
    """Placed text with every curly apostrophe written straight, for like-for-like compare."""
    return placed.replace(CURLY, "'")


def tokens(text):
    return [(m.start(), m.end(), m.group()) for m in re.finditer(r"\S+", text)]


def test_curly_and_straight_apostrophe_place_identically_at_every_group_size():
    for w in range(breaths.MIN_WORDS_PER_GROUP, breaths.MAX_WORDS_PER_GROUP + 1):
        r = rules(words_per_group=w, max_per_reply=6)
        assert straight(breaths.place(LINE_7_CURLY, INWORLD, r)) == \
            breaths.place(LINE_7_STRAIGHT, INWORLD, r), f"words_per_group={w}"


def test_default_rules_never_split_two_oclock_with_a_curly_apostrophe():
    placed = breaths.place(LINE_7_CURLY, INWORLD, rules())
    assert "two o’clock" in placed
    assert not MARK_RE.search(placed.split("two", 1)[1].split("o’clock", 1)[0])


def test_no_group_size_puts_a_breath_inside_two_oclock():
    for w in range(breaths.MIN_WORDS_PER_GROUP, breaths.MAX_WORDS_PER_GROUP + 1):
        placed = breaths.place(LINE_7_CURLY, INWORLD, rules(words_per_group=w, max_per_reply=6))
        assert "two o’clock" in placed, f"words_per_group={w}: {placed!r}"
        assert not re.search(r"two\s*\[(?:deep breath|breath)\]\s*o’clock", placed), \
            f"words_per_group={w}: {placed!r}"


def test_the_default_group_size_is_the_one_that_used_to_split_it():
    # Before the fix this exact call gave "at two [breath] o’clock?" (line 7, default rules).
    placed = breaths.place(LINE_7_CURLY, INWORLD, rules())
    assert placed == LINE_7_CURLY


def test_no_breath_stands_right_before_or_inside_two_oclock():
    # TEST-CHANGE 2026-12-21: "at two o’clock" is a number time, protected like "before
    # Friday". Before this change, 11 words per group put a breath right after "at".
    for w in range(breaths.MIN_WORDS_PER_GROUP, breaths.MAX_WORDS_PER_GROUP + 1):
        placed = breaths.place(LINE_7_CURLY, INWORLD, rules(words_per_group=w, max_per_reply=6))
        assert "at two o’clock?" in placed, (w, placed)
        assert not re.search(r"\[(?:deep breath|breath)\]\s+at two o’clock", placed), (w, placed)
    assert breaths.place(LINE_7_CURLY, INWORLD, rules(words_per_group=11, max_per_reply=6)) \
        == LINE_7_CURLY


def test_protected_spans_cover_two_oclock_with_either_apostrophe():
    for text in ("at two o’clock and then home", "at two o'clock and then home"):
        toks = tokens(text)
        spans, _ = breaths._protected_spans(toks, text)
        covered = any(a <= 1 and 2 <= b for a, b in spans)  # "two" is token 1, "o’clock" 2
        assert covered, f"{text!r}: spans={spans}"


def test_other_curly_words_are_not_over_protected():
    straight_text = "I'm sorry, don't rush. We'll take it slowly, and it's fine to rest now."
    curly_text = straight_text.replace("'", CURLY)
    for w in (5, 7, 9, 12):
        r = rules(words_per_group=w)
        a = straight(breaths.place(curly_text, INWORLD, r))
        b = breaths.place(straight_text, INWORLD, r)
        assert a == b, f"words_per_group={w}"
        if w < 12:
            assert MARK_RE.search(a), "a group breath is still placed in this sentence"


@pytest.mark.parametrize("apostrophe", ["\u2018", "\u02bc"])  # ‘ and ʼ
def test_the_other_curly_apostrophe_forms_are_protected_too(apostrophe):
    text = LINE_7_STRAIGHT.replace("'", apostrophe)
    placed = breaths.place(text, INWORLD, rules())
    word = f"o{apostrophe}clock"
    assert f"two {word}" in placed
    assert not MARK_RE.search(placed.split("two", 1)[1].split(word, 1)[0])


def test_with_the_switch_off_the_curly_text_is_unchanged():
    assert breaths.place(LINE_7_CURLY, INWORLD, rules(enabled=False)) == LINE_7_CURLY
