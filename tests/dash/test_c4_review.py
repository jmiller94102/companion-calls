"""Cases for C4's second review findings: private names and short phrases, another person's
relationship, more finding words, ornament quotes and nested single quotes.

Unlocked companion to tests/dash/test_c4_family.py (which is locked): these cases are proposed
for a TEST-CHANGE to be logged on main, then folded into the locked check."""
import datetime as dt

import pytest

from dashboard import family, queries
from db import contract
from tests.contract.seeded import fid, seeded_url
from tests.dash.test_c2_pages import add, base, browser, change, fresh, page  # noqa: F401
from tests.dash.test_c4_family import (ALPHA, SEEDED_MODES, check_family, never_in_html,
                                       sections_for, set_note)

MONDAY = dt.date(2026, 11, 30)


def passes(text, hidden=(), said=()):
    note = {"week_of": MONDAY, "subject": "Your week", "sections": {"story": text}}
    return family.passes(note, [{"day": MONDAY, "text": s} for s in said], list(hidden))


# ---------- a private name or short phrase, in another form ----------

@pytest.mark.parametrize("kept,text", [
    ("Will Harris", "Will came by."),
    ("Will Harris owes her money", "Will came by."),
    ("Will Harris owes her money", "WILL CAME BY."),
    ("Will Harris owes her money", "Harris stopped in."),
    ("He is dying", "Someone who died came up."),
    ("He is dying", "She thought about death."),
    ("He is dying", "He is dying."),
    ("My neighbor José borrowed money and hasn't paid it back.", "Jose stopped by."),
], ids=["first name of a name", "first name in a sentence", "upper case", "last name",
        "died", "death", "the same words", "accent dropped"])
def test_part_of_a_private_name_or_short_phrase_is_withheld(kept, text):
    assert not passes(text, hidden=[kept])


@pytest.mark.parametrize("kept,text", [
    ("He is dying", "Lily called about the swim team."),
    ("Will Harris owes her money", "The garden is lovely."),
    ("He is lying to me", "He told the truth."),
], ids=["unrelated", "unrelated to a name", "unrelated to lying"])
def test_unrelated_words_do_not_withhold(kept, text):
    assert passes(text, hidden=[kept])


@pytest.mark.parametrize("kept,text", [
    ("He is lying to me", "He lies."),
    ("He is lying to me", "He lied."),
    ("He is lying to me", "The lying stopped."),
    ("She memorised the recipe", "She memorized it."),
], ids=["lies", "lied", "lying", "memorised"])
def test_another_form_of_a_private_phrase_is_withheld(kept, text):
    assert not passes(text, hidden=[kept])


# ---------- more finding words ----------

MORE_FINDINGS = ["pausing", "pauses", "paused", "repetition", "repeated", "repeating", "unwell",
                 "cancer", "cancers", "stroke", "strokes", "tripped", "tripping", "trip",
                 "nurse", "nurses", "nursed", "nursing", "prescription", "prescriptions",
                 "prescribed", "prescribing", "mood", "moods", "wellbeing", "tired", "lonely",
                 "dying", "died", "dead", "death", "hip", "hips", "knee", "knees", "broke",
                 "broken", "crisis", "abuse", "abused", "suicide", "clinic", "clinics",
                 "therapy", "heart", "emergency", "emergencies", "ambulance", "clinician",
                 "wandering", "fraud", "bruise", "bruised", "fracture", "disoriented",
                 "deteriorating", "stumbled", "memorised", "memorized"]
MORE_FINE = ["nursery", "tripod", "stroller", "sport", "pastry"]


@pytest.mark.parametrize("word", MORE_FINDINGS)
def test_another_form_of_a_finding_word_is_withheld(word):
    assert not passes(f"She said it, {word}, and more.")


@pytest.mark.parametrize("word", MORE_FINE)
def test_a_word_that_only_looks_like_a_finding_word_is_not(word):
    assert passes(f"Ask about the {word} today.")


# ---------- ornament quotes and nested single quotes ----------

@pytest.mark.parametrize("text", [
    "She said 「the red kettle」.", "She said 『the red kettle』.",
    "She said 〝the red kettle〞.", "She said 〟the red kettle〝.",
    "She said ❛the red kettle❜.", "She said ❝the red kettle❞.",
    "She said ‵the red kettle′.", "She said ﹁the red kettle﹂.",
    "She said 「The blue kettle sang.」.",
], ids=["corner brackets", "white corner brackets", "double prime", "reversed double prime",
        "ornament single", "ornament double", "reversed prime", "cjk brackets",
        "even hers in corner brackets"])
def test_ornament_quotes_are_withheld(text):
    assert not passes(text, said=["I hated it, truly.", "The blue kettle sang."])


@pytest.mark.parametrize("text", [
    "She said 'He said 'the red kettle''.",
    "She said s'the red kettle'.",
    "red's'",
    "She said 'the Smiths' kettle'.",
    "She said 'the red kettle's'.",
    "She said 'the red kettle's'.",
], ids=["nested", "after an s", "apostrophe pair after s", "possessive-looking close",
        "closing after s", "closing after s with mark"])
def test_nested_or_misplaced_single_quotes_are_withheld(text):
    assert not passes(text, said=["I hated it, truly.", "The blue kettle sang."])


@pytest.mark.parametrize("text", [
    "She said 'blue kettle' at the Smiths' house.",
    "Ask about her sister's garden and the Smiths' kettle.",
], ids=["quote and plural possessive", "possessives only"])
def test_a_plural_possessive_beside_a_quote_is_not_a_quote(text):
    assert passes(text, said=["I hated it, truly.", "The blue kettle sang."])


# ---------- the preview and its query ----------

def test_a_private_persons_relationship_is_among_the_hidden_text(fresh):
    add("people", id=fid("b907"), resident_id=ALPHA, name="Zed", relationship="boyfriend",
        share_level="private")
    with contract.connect(seeded_url()) as c:
        hidden = [r["text"] for r in queries.family_hidden(c, ["fake"])]
    assert "boyfriend" in hidden


def test_a_private_persons_relationship_withholds_the_note(base, page, fresh):
    add("people", id=fid("b907"), resident_id=ALPHA, name="Zed", relationship="boyfriend",
        share_level="private")
    set_note(ALPHA, sections_for("Apple") | {"people": ["Her boyfriend came by."]})
    check_family(page, base, SEEDED_MODES, withheld={ALPHA})
    never_in_html(page, ["boyfriend", "Apple"])


def test_a_private_name_passes_to_the_note_as_its_first_name_only(base, page, fresh):
    add("people", id=fid("b907"), resident_id=ALPHA, name="Will Harris", relationship="friend",
        share_level="private")
    set_note(ALPHA, sections_for("Apple") | {"people": ["Will came by."]})
    check_family(page, base, SEEDED_MODES, withheld={ALPHA})
    never_in_html(page, ["Will", "Apple"])


def test_a_private_short_phrase_with_another_ending_withholds_the_note(base, page, fresh):
    add("episodes", id=fid("b908"), resident_id=ALPHA, happened_on="2026-12-01",
        text="He is dying", share_level="private")
    set_note(ALPHA, sections_for("Apple") | {"people": ["Someone who died came up."]})
    check_family(page, base, SEEDED_MODES, withheld={ALPHA})
    never_in_html(page, ["died", "Apple"])


def test_a_new_finding_word_withholds_the_note(base, page, fresh):
    set_note(ALPHA, sections_for("Apple") | {"joys": ["Apple PAUSING here."]})
    check_family(page, base, SEEDED_MODES, withheld={ALPHA})
    never_in_html(page, ["Apple"])


def test_an_ornament_quote_withholds_the_note(base, page, fresh):
    set_note(ALPHA, sections_for("Apple") | {"story": "She said 「the red kettle」."})
    check_family(page, base, SEEDED_MODES, withheld={ALPHA})
    never_in_html(page, ["Apple"])


ALERT = dict(id=fid("e901"), resident_id=ALPHA, level="same_day", kind="wrong_memory",
             source="judge", status="closed",
             excerpt=[{"turn_no": 1, "speaker": "resident", "text": "Velvet Lantern"}],
             companion_said="Cobalt Anchor", created_at="2026-12-01T12:00:00+00:00")


def test_an_alerts_excerpt_and_companion_words_are_among_the_hidden_text(fresh):
    add("alerts", **ALERT)
    with contract.connect(seeded_url()) as c:
        hidden = [r["text"] for r in queries.family_hidden(c, ["fake"])]
    assert "Velvet Lantern" in hidden and "Cobalt Anchor" in hidden


def test_an_alerts_words_withhold_the_note(base, page, fresh):
    add("alerts", **ALERT)
    set_note(ALPHA, sections_for("Apple") | {"people": ["About the velvet lantern."]})
    check_family(page, base, SEEDED_MODES, withheld={ALPHA})
    never_in_html(page, ["velvet", "Apple"])


def test_the_companions_words_on_an_alert_withhold_the_note(base, page, fresh):
    add("alerts", **ALERT)
    set_note(ALPHA, sections_for("Apple") | {"people": ["About the cobalt anchor."]})
    check_family(page, base, SEEDED_MODES, withheld={ALPHA})
    never_in_html(page, ["cobalt", "Apple"])
