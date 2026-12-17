"""Milestone C4: the family update preview. Normal shows the email, hold shows none.

Every page is compared whole, line by line, with lines built here from the database rows. The
mode each resident should be in is written in the test, never worked out by the app. Planted
words differ for every resident and part, so a swap or a leak shows. Tests that change the
database reseed it afterwards.

Promises: the mode is the strictest of the stored status, the note and the contract's rule; quiet
drops the verdict, story, people and gentle note; no consent, no recipient or a failed check
means no email; no findings, no unmatched quote and nothing private reaches a preview; only this
mode's sources; nothing is written."""
import datetime as dt
import re

import psycopg
import pytest
from psycopg.types.json import Jsonb

from dashboard import family, queries
from db import contract
from tests.contract.seeded import fid, rows, seeded_url
from tests.dash.test_c2_banner import fetch
from tests.dash.test_c2_pages import (RESIDENTS, add, base, browser, change, fresh,  # noqa: F401
                                      in_process, inventory, lines, one, only, page, seen)
from tests.dash.test_c3_trends import (UNSEEN_TEXT, assert_whole_page, every_table,
                                       in_process_quiet)

ALPHA, BRAVO, CHARLIE, DELTA = RESIDENTS
SEEDED_MODES = {ALPHA: "normal", BRAVO: "normal", CHARLIE: "quiet", DELTA: "hold"}
STRICT = ["normal", "quiet", "hold"]

NOTICE = "A preview of each weekly family email. Nothing is sent from this page."
HELD = "On hold. No email goes to the family until a care coordinator has spoken with them."
NO_CONSENT = "No email: there is no consent to send a family update."
NO_NOTE = "No family note yet."
NOT_WRITTEN = "No email was written for this week."
NO_RECIPIENT = "No email: no family member is set to receive it."
WITHHELD = "No email: the note failed a safety check and needs a person to look at it."
SIGN_OFF = ("These notes come from {}'s daily chats with the companion. They share moments, "
            "not medical information.")
# The J3 staff surface (TEST-CHANGE 2026-12-16): a held resident's reason and lift form.
FORM_LINES = ["When did a care coordinator speak with the family? (UTC)", "Lift hold"]
STAFF_REASON = ("staff", "Held by staff.")
URGENT_REASON = ("urgent_alert", "Held: an urgent alert was raised in the last 7 days.")

# section key, the preview's heading, shown in a quiet week
PARTS = [("week_sentence", "The week in a sentence", False),
         ("joys", "Moments of joy", True),
         ("story", "A story from the week", False),
         ("people", "People mentioned", False),
         ("talk_about", "Things to talk about", True),
         ("gentle_note", "A gentle note", False),
         ("days_line", None, True)]
PART_IDS = {"week_sentence": "email-week-sentence", "joys": "email-joys", "story": "email-story",
            "people": "email-people", "talk_about": "email-talk", "gentle_note": "email-gentle",
            "days_line": "email-days"}


# ---------- what the database says ----------

def squash(text):
    return " ".join(text.split())


def resident(who):
    return one("select * from residents where id = %s", who)


def newest_note(who, sources):
    found = rows("select * from family_updates where resident_id = %s and data_source = any(%s) "
                 "order by week_of desc limit 1", who, list(sources))
    return found[0] if found else None


def consented(who):
    return bool(rows("select 1 from consents where resident_id = %s and kind = 'family_update' "
                     "and consented and withdrawn_at is null "
                     "and share_with in ('family', 'clinician_and_family')", who))


def recipients(who):
    return [r["name"] for r in rows(
        "select name from family_recipients where resident_id = %s and active order by name", who)]


def family_name(who):
    found = rows("select family_name from family_prefs where resident_id = %s", who)
    r = resident(who)
    return (found and found[0]["family_name"]) or r["preferred_name"] or r["first_name"]


def items(value):
    return [x for x in (value if isinstance(value, list) else [value]) if x]


def hold_reason(who):
    """The J3 reason on a held resident's section: (data-reason, line) or None.
    Staff set the hold, or an urgent alert raised in the last 7 days holds her."""
    status = rows("select mode, set_by from family_update_status where resident_id = %s", who)
    if status and status[0]["mode"] == "hold" and status[0]["set_by"] == "staff":
        return STAFF_REASON
    recent = rows("select 1 from alerts where resident_id = %s and level = 'urgent' "
                  "and created_at > now() - interval '7 days' and created_at <= now()", who)
    return URGENT_REASON if recent else None


def expected(who, mode, sources, withheld):
    """(lines, test ids) of one resident's section, in the mode the test says she is in."""
    r = resident(who)
    name = " ".join(filter(None, [r["first_name"], r["last_name"]]))
    tag = {"resident": 1, "family-mode": 1}
    if r["data_source"] == "sim":
        name += " SIM"
        tag["sim-tag"] = 1
    out = [name, f"Family update mode: {mode}"]
    note = newest_note(who, sources)
    if note:
        status = note["status"].replace("_", " ")
        out.append(f"Note for the week of {note['week_of']}: {status}.")
        tag["note-week"] = 1
    reason = hold_reason(who) if mode == "hold" else None
    if reason:
        out.append(reason[1])
        tag["family-reason"] = 1
    why = None
    if mode == "hold":
        why = ("held", HELD)
    elif not consented(who):
        why = ("no-consent", NO_CONSENT)
    elif not note:
        why = ("no-note", NO_NOTE)
    elif not note["sections"]:
        why = ("not-written", NOT_WRITTEN)
    elif not recipients(who):
        why = ("no-recipient", NO_RECIPIENT)
    elif who in withheld:
        why = ("withheld", WITHHELD)
    if why:
        tag[why[0]] = 1
        out.append(why[1])
        if reason:
            out += FORM_LINES
            tag["lift-hold"] = 1
        return out, tag
    tag.update({"email": 1, "email-to": 1, "email-subject": 1, "email-signoff": 1})
    subject = "Your week" if mode == "quiet" else note["subject"]
    out += [f"To: {', '.join(recipients(who))}", f"Subject: {squash(subject or 'Your week')}"]
    for key, heading, in_quiet in PARTS:
        said = items(note["sections"].get(key))
        if mode == "quiet":
            said = said[:2] if key == "joys" else said if in_quiet else []
        if not said:
            continue
        tag[PART_IDS[key]] = 1
        out += [*([heading] if heading else []), *[squash(x) for x in said]]
    out.append(SIGN_OFF.format(family_name(who)))
    return out, tag


def check_family(page, base, modes, withheld=(), sources=("fake",)):
    """The whole page: every resident's section, every line, every test id, nothing else."""
    assert page.goto(base + "/family").status == 200
    return check_shown(page, modes, withheld, sources)


def check_shown(page, modes, withheld=(), sources=("fake",)):
    who_all = [str(r["id"]) for r in rows(
        "select id from residents where data_source = any(%s) order by first_name, id",
        list(sources))]
    found = {e.get_attribute("data-id"): e for e in seen(page, "resident")}
    assert list(found) == who_all
    total, body, labels = {"family-notice": 1}, [], []
    for who, section in found.items():
        want, tags = expected(who, modes[who], sources, withheld)
        assert lines(section) == want, who
        for key, n in tags.items():
            total[key] = total.get(key, 0) + n
        if "lift-hold" in tags:
            labels += ['<input type="datetime-local" name="family_contacted_at">',
                       '<button type="submit">Lift hold</button>']
        body += want
        assert section.get_attribute("data-mode") == modes[who], who
        warn = section.get_by_test_id("family-mode").locator(".tag.warn").count()
        assert warn == int(modes[who] == "hold"), who
        assert section.locator("a").count() == 0, who
        assert section.locator("form").count() == int("lift-hold" in tags), who
        if "family-reason" in tags:
            assert only(section, "family-reason").get_attribute("data-reason") == hold_reason(who)[0]
        held = [k for k in tags if k in ("held", "no-consent", "no-note", "not-written",
                                         "no-recipient", "withheld")]
        held_line = want[-3] if "lift-hold" in tags else want[-1]  # the form's two lines follow it
        for reason in held:
            assert only(section, reason).inner_text() == held_line, who
        for testid in [t for t in tags if t.startswith("email")]:
            only(section, testid)
    if not who_all:
        total["empty"] = 1
        body = ["No residents yet."]
    assert inventory(page) == total
    assert page.title() == "Family update preview · Companion calls"
    assert_whole_page(page, ["Family update preview", NOTICE, *body], labels)
    return total


def emails(page):
    return {e.get_attribute("data-id") for e in seen(page, "resident")
            if seen(e, "email")}


# ---------- planting ----------

def sections_for(tag):
    """Planted words that share no telling word with any seeded alert or flag text."""
    return {"week_sentence": f"{tag} week sentence.",
            "joys": [f"{tag} joy one.", f"{tag} joy second.", f"{tag} joy third."],
            "story": f"{tag} tale.",
            "people": [f"{tag} person one.", f"{tag} person next."],
            "talk_about": [f"{tag} talk one.", f"{tag} talk next."],
            "gentle_note": f"{tag} gentle note.", "days_line": f"{tag} days line."}


def set_note(who, sections, subject="Planted subject", week="2026-11-30", mode=None):
    change("update family_updates set sections = %s, subject = %s, mode = coalesce(%s, mode) "
           "where resident_id = %s and week_of = %s", Jsonb(sections), subject, mode, who, week)


def plant_full():
    """Every resident has every part, in her own words, and recipients of her own."""
    for who, tag in zip(RESIDENTS, ["Apple", "Birch", "Cedar", "Dahlia"]):
        set_note(who, sections_for(tag), f"{tag} subject")
        add("family_recipients", id=fid("5" + who[-3:]), resident_id=who, name=f"{tag} Cousin",
            relationship="cousin", email="cousin@example.com", active=True)
        add("family_recipients", id=fid("6" + who[-3:]), resident_id=who, name=f"{tag} Removed",
            relationship="nephew", email="removed@example.com", active=False)
    change("update family_prefs set family_name = first_name_of.n from (select id, "
           "'Auntie ' || first_name as n from residents) as first_name_of "
           "where resident_id = first_name_of.id")


def never_in_html(page, tags):
    html = page.content()
    assert [t for t in tags if t in html] == []


# ---------- the seeded week ----------

def test_the_seeded_week_normal_shows_the_email_hold_shows_none(base, page):
    total = check_family(page, base, SEEDED_MODES)
    assert (total["resident"], total["email"], total["held"]) == (4, 3, 1)
    assert emails(page) == {ALPHA, BRAVO, CHARLIE}
    alpha = page.locator(f'[data-testid="resident"][data-id="{ALPHA}"]')
    assert only(alpha, "email-to").inner_text() == "To: Test Family Alpha"
    assert only(alpha, "email-days").inner_text() == "We spoke on 7 of 7 days this week."
    assert "Six little green ones" in only(alpha, "email-joys").inner_text()
    charlie = page.locator(f'[data-testid="resident"][data-id="{CHARLIE}"]')
    assert seen(charlie, "email-week-sentence") == []
    never_in_html(page, ["A week of books and Biscuit", "Dana.", "Test Family Delta"])


def test_every_part_of_every_note_is_its_own_and_the_mode_shapes_it(base, page, fresh):
    plant_full()
    total = check_family(page, base, SEEDED_MODES)
    assert total["email"] == 3 and total["email-story"] == 2 and total["email-gentle"] == 2
    never_in_html(page, ["Dahlia", "Cedar week", "Cedar tale", "Cedar person", "Cedar gentle",
                         "Cedar joy third", "Cedar subject", "Removed", "cousin@example.com"])
    charlie = page.locator(f'[data-testid="resident"][data-id="{CHARLIE}"]')
    assert only(charlie, "email-joys").locator("li").all_inner_texts() == [
        "Cedar joy one.", "Cedar joy second."]


def test_empty_parts_and_missing_names_are_left_out_not_padded(base, page, fresh):
    set_note(ALPHA, {"week_sentence": "", "joys": [], "story": None, "people": [],
                     "talk_about": ["Only this."], "gentle_note": None, "days_line": ""}, None)
    set_note(BRAVO, {"days_line": "We spoke on 0 of 7 days this week."}, "")
    set_note(CHARLIE, {"joys": [], "talk_about": [], "days_line": "Quiet days."})
    change("delete from family_prefs where resident_id = %s", ALPHA)
    change("update family_prefs set family_name = null where resident_id = %s", BRAVO)
    change("update residents set preferred_name = null where id = %s", BRAVO)
    change("update residents set preferred_name = 'Al' where id = %s", ALPHA)
    total = check_family(page, base, SEEDED_MODES)
    assert total["email"] == 3 and total["email-talk"] == 1
    assert total.get("email-joys", 0) == 0


# ---------- the mode ----------

def set_status(who, mode, set_by="system"):
    change("update family_update_status set mode = %s, set_by = %s where resident_id = %s",
           mode, set_by, who)


def alert(who, level, status="open", days_ago=0, tail="e901"):
    add("alerts", id=fid(tail), resident_id=who, level=level, kind="stop_request",
        source="trend_job", status=status,
        created_at=(dt.datetime.now(dt.UTC) - dt.timedelta(days=days_ago, minutes=5)).isoformat())


def flag(who, status):
    add("clinician_flags", id=fid("f901"), resident_id=who, status=status, metrics={},
        excerpts=[])


@pytest.mark.parametrize("stored", STRICT)
@pytest.mark.parametrize("written", STRICT)
def test_the_stricter_of_the_stored_mode_and_the_note_mode_wins(base, page, fresh, stored, written):
    plant_full()
    set_status(ALPHA, stored)
    set_note(ALPHA, sections_for("Apple"), "Apple subject", mode=written)
    want = max(stored, written, key=STRICT.index)
    check_family(page, base, {**SEEDED_MODES, ALPHA: want})
    assert (ALPHA in emails(page)) == (want != "hold")


@pytest.mark.parametrize("what,arrange,want", [
    ("urgent alert just now", lambda: alert(ALPHA, "urgent", "acknowledged"), "hold"),
    ("urgent alert closed, six days old", lambda: alert(ALPHA, "urgent", "closed", 6), "hold"),
    ("urgent alert closed, eight days old", lambda: alert(ALPHA, "urgent", "closed", 8), "normal"),
    ("same day alert open", lambda: alert(ALPHA, "same_day"), "quiet"),
    ("same day alert acknowledged", lambda: alert(ALPHA, "same_day", "acknowledged"), "quiet"),
    ("same day alert closed", lambda: alert(ALPHA, "same_day", "closed"), "normal"),
    ("weekly trend open", lambda: alert(ALPHA, "weekly_trend"), "quiet"),
    ("system alert open", lambda: alert(ALPHA, "system"), "normal"),
    ("new flag", lambda: flag(ALPHA, "new"), "quiet"),
    ("reviewed flag", lambda: flag(ALPHA, "reviewed"), "normal"),
    ("no stored status", lambda: change(
        "delete from family_update_status where resident_id = %s", ALPHA), "normal"),
], ids=lambda x: x if isinstance(x, str) else "")
def test_the_contract_rule_applies_to_her_and_only_her(base, page, fresh, what, arrange, want):
    plant_full()
    arrange()
    check_family(page, base, {**SEEDED_MODES, ALPHA: want})


def test_the_first_note_after_a_hold_is_quiet(base, page, fresh):
    plant_full()
    monday = dt.datetime.now(dt.UTC).date()
    monday -= dt.timedelta(days=monday.weekday())
    change("update family_updates set mode = 'hold' where resident_id = %s", ALPHA)
    add("family_updates", id=fid("d901"), resident_id=ALPHA, week_of=monday, mode="normal",
        status="read_to_resident", subject="Newest subject", sections=sections_for("Newest"))
    check_family(page, base, {**SEEDED_MODES, ALPHA: "quiet"})
    never_in_html(page, ["Apple joy", "Apple talk", "Apple days"])


def test_only_the_newest_note_is_previewed_whenever_it_was_written(base, page, fresh):
    plant_full()
    for tail, week in [("d902", "2026-11-23"), ("d903", "2026-11-16")]:
        add("family_updates", id=fid(tail), resident_id=BRAVO, week_of=week, mode="normal",
            status="sent", subject="Older subject", sections=sections_for("Older"))
    check_family(page, base, SEEDED_MODES)
    never_in_html(page, ["Older"])


# ---------- consent, recipients, nothing to send ----------

MINE = "where kind = 'family_update' and resident_id = %s"


@pytest.mark.parametrize("change_sql,shows", [
    (f"delete from consents {MINE}", False),
    (f"update consents set consented = false {MINE}", False),
    (f"update consents set withdrawn_at = now() {MINE}", False),
    (f"update consents set share_with = 'clinician' {MINE}", False),
    (f"update consents set share_with = null {MINE}", False),
    (f"update consents set share_with = 'clinician_and_family' {MINE}", True),
])
def test_only_her_own_family_update_consent_shows_an_email(base, page, fresh, change_sql, shows):
    """Everyone else still consents, and so does she for every other kind."""
    plant_full()
    change("update consents set consented = true, share_with = 'family', withdrawn_at = null")
    change(change_sql, ALPHA)
    check_family(page, base, SEEDED_MODES)
    assert (ALPHA in emails(page)) == shows and BRAVO in emails(page)
    if not shows:
        never_in_html(page, ["Apple"])


def test_no_recipient_no_note_and_no_sections_mean_no_email(base, page, fresh):
    change("update family_recipients set active = false where resident_id = %s", ALPHA)
    change("delete from family_updates where resident_id = %s", BRAVO)
    change("update family_updates set sections = null, mode = 'normal' where resident_id = %s",
           CHARLIE)
    set_status(CHARLIE, "normal")
    change("delete from clinician_flags")
    change("update alerts set status = 'closed'")
    total = check_family(page, base, {**SEEDED_MODES, CHARLIE: "normal"})
    assert (total["no-recipient"], total["no-note"], total["not-written"], total["held"]) == (
        1, 1, 1, 1)
    assert "email" not in total
    never_in_html(page, ["Six little", "Test Family"])


# ---------- what may never reach a family ----------

FINDINGS = ["score", "scores", "flag", "flags", "trend", "trends", "health", "healthy", "memory",
            "forgot", "forget", "forgets", "declined", "decline", "declining", "pause", "pauses",
            "confused", "confusion", "sleep", "slept", "sleeping", "pain", "painful", "alert",
            "alerts", "scam", "diagnosis", "diagnosed", "cognitive", "dementia", "symptom",
            "symptoms", "risk", "worried", "medication"]


@pytest.mark.parametrize("word", FINDINGS)
def test_a_note_holding_a_finding_word_is_withheld(base, page, fresh, word):
    set_note(ALPHA, sections_for("Apple") | {"joys": [f"Apple {word.upper()} here."]})
    check_family(page, base, SEEDED_MODES, withheld={ALPHA})
    never_in_html(page, ["Apple"])


@pytest.mark.parametrize("key", ["subject", *[k for k, _, _ in PARTS]])
def test_every_part_of_a_note_is_checked(base, page, fresh, key):
    """Quiet or normal, the whole stored note is checked, shown or not."""
    plant_full()
    for who, tag in [(ALPHA, "Apple"), (CHARLIE, "Cedar")]:
        said = sections_for(tag)
        if key == "subject":
            set_note(who, said, "Her decline")
        else:
            said[key] = ["Her decline"] if isinstance(said[key], list) else "Her decline"
            set_note(who, said, f"{tag} subject")
    check_family(page, base, SEEDED_MODES, withheld={ALPHA, CHARLIE})
    never_in_html(page, ["Apple", "Cedar", "Her decline"])


def said_in(call, speaker="resident", private=False, turn_no=90, text="The blue kettle sang."):
    add("turns", call_id=fid(call), turn_no=turn_no, speaker=speaker, text=text, private=private,
        started_ms=900000, ended_ms=901000)


@pytest.mark.parametrize("line,arrange,shows", [
    ('She said "The blue kettle sang." today.', lambda: said_in("c101"), True),
    ('She said "blue kettle" today.', lambda: said_in("c107"), True),
    ('She said "The blue kettle sang," today.', lambda: said_in("c101"), True),
    ("She said “The blue kettle sang.” today.", lambda: said_in("c101"), True),
    ('She said "The blue kettle sang." today.', lambda: None, False),
    ('She said "The blue kettle sings." today.', lambda: said_in("c101"), False),
    ('She said "the blue kettle sang." today.', lambda: said_in("c101"), False),
    ('She said "The blue kettle sang." today.', lambda: said_in("c201"), False),
    ('She said "The blue kettle sang." today.', lambda: said_in("c101", "companion"), False),
    # her private turn says more than the quote, so only the quote rule can withhold it
    ('She said "The blue kettle sang." today.',
     lambda: said_in("c101", private=True, text="The blue kettle sang. Then it rained."), False),
    ('She said "The blue kettle sang.', lambda: said_in("c101"), False),
    ("She said “The green kettle.” today.", lambda: said_in("c101"), False),
    ('"blue kettle" and "red kettle".', lambda: said_in("c101"), False),
], ids=["word for word", "part of her turn", "comma inside", "curly", "never said",
        "one word changed", "case changed", "another resident said it", "the companion said it",
        "said in private", "unclosed quote", "curly never said", "second quote false"])
def test_a_quote_must_be_hers_word_for_word_this_week(base, page, fresh, line, arrange, shows):
    arrange()
    set_note(ALPHA, sections_for("Apple") | {"story": line})
    check_family(page, base, SEEDED_MODES, withheld=set() if shows else {ALPHA})


@pytest.mark.parametrize("day,shows", [("2026-11-29 20:00", False), ("2026-11-30 09:00", True),
                                       ("2026-12-06 22:00", True), ("2026-12-07 09:00", False)])
def test_a_quote_comes_from_the_notes_own_week_in_her_time(base, page, fresh, day, shows):
    add("calls", id=fid("c902"), resident_id=ALPHA, status="completed",
        scheduled_at=f"{day} America/Los_Angeles")
    said_in("c902")
    set_note(ALPHA, sections_for("Apple") | {"story": 'She said "The blue kettle sang."'})
    check_family(page, base, SEEDED_MODES, withheld=set() if shows else {ALPHA})


HIDDEN = [("private turn", lambda who, level: said_in(
              f"c{who[-1]}01", private=level != "share", text="Velvet Harbor")),
          ("fact", lambda who, level: add(
              "facts", id=fid("b901"), resident_id=who, category="other", text="Velvet Harbor",
              first_seen_at="2026-12-01T12:00:00+00:00",
              last_confirmed_at="2026-12-01T12:00:00+00:00", share_level=level)),
          ("episode", lambda who, level: add(
              "episodes", id=fid("b902"), resident_id=who, happened_on="2026-12-01",
              text="Velvet Harbor", share_level=level)),
          ("story", lambda who, level: add(
              "stories", id=fid("b903"), resident_id=who, summary="Velvet Harbor",
              told_on=["2026-12-01"], share_level=level)),
          ("person's details", lambda who, level: add(
              "people", id=fid("b904"), resident_id=who, name="Zed", details="Velvet Harbor",
              share_level=level)),
          ("person's news", lambda who, level: add(
              "people", id=fid("b905"), resident_id=who, name="Zed",
              status_notes="Velvet Harbor", share_level=level)),
          ("person's name", lambda who, level: add(
              "people", id=fid("b906"), resident_id=who, name="Harbor", share_level=level))]


@pytest.mark.parametrize("level", ["private", "sensitive"])
@pytest.mark.parametrize("what,plant", HIDDEN, ids=[h[0] for h in HIDDEN])
def test_nothing_private_or_sensitive_of_hers_reaches_the_family(base, page, fresh, what, plant,
                                                                level):
    plant(ALPHA, level)
    set_note(ALPHA, sections_for("Apple") | {"people": ["About velvet harbor, a lot."]})
    check_family(page, base, SEEDED_MODES, withheld={ALPHA})
    never_in_html(page, ["velvet", "Velvet", "Apple"])


@pytest.mark.parametrize("who,level", [(ALPHA, "share"), (BRAVO, "private")],
                         ids=["hers to share", "another resident's secret"])
def test_shareable_or_someone_elses_words_do_not_withhold_her_note(base, page, fresh, who, level):
    for _, plant in HIDDEN[1:]:
        plant(who, level)
        set_note(ALPHA, sections_for("Apple") | {"people": ["About velvet harbor, a lot."]})
        check_family(page, base, SEEDED_MODES)
        change("delete from facts where id = %s", fid("b901"))
        change("delete from episodes where id = %s", fid("b902"))
        change("delete from stories where id = %s", fid("b903"))
        change("delete from people where id in (%s, %s, %s)", fid("b904"), fid("b905"),
               fid("b906"))


def test_a_private_name_inside_another_word_does_not_withhold(base, page, fresh):
    add("people", id=fid("b906"), resident_id=ALPHA, name="Ann", share_level="private")
    set_note(ALPHA, sections_for("Apple") | {"people": ["The annual show."]})
    check_family(page, base, SEEDED_MODES)


def test_the_email_never_holds_a_finding_word_on_the_seeded_week(base, page):
    assert page.goto(base + "/family").status == 200
    said = " ".join(e.inner_text() for e in seen(page, "email")).lower()
    assert "herbert" in said
    assert [w for w in FINDINGS if f" {w} " in said] == []


# ---------- sources ----------

def test_only_this_modes_sources_are_previewed(base, page, fresh):
    plant_full()
    change("update residents set data_source = 'sim' where id = %s", BRAVO)
    add("family_updates", id=fid("d904"), resident_id=ALPHA, week_of="2026-12-07", mode="normal",
        status="draft", subject="Sim subject", sections=sections_for("Simulated"))
    change("update family_updates set data_source = 'sim' where id = %s", fid("d904"))
    change("update family_updates set data_source = 'sim' where resident_id = %s", CHARLIE)
    total = check_family(page, base, SEEDED_MODES)
    assert (total["resident"], total["no-note"]) == (3, 1)
    never_in_html(page, ["Simulated", "Birch", "Cedar"])


def test_a_quote_from_a_call_of_another_source_does_not_count(base, page, fresh):
    change("update calls set data_source = 'sim' where id = %s", fid("c105"))
    check_family(page, base, SEEDED_MODES, withheld={ALPHA})


def test_live_mode_reads_sim_rows_and_tags_them(page, fresh, monkeypatch):
    change("update residents set data_source = 'sim' where id = %s", ALPHA)
    monkeypatch.setattr(contract, "readable_sources", lambda mode=None: ["fake", "sim"])
    page.set_content(in_process().get("/family").text)
    check_shown(page, SEEDED_MODES, sources=["fake", "sim"])
    assert only(page, "sim-tag").inner_text() == "SIM"


FAMILY_QUERIES = ["family_notes", "family_consents", "family_recipients", "family_names",
                  "family_lines", "family_hidden"]


@pytest.mark.parametrize("name", FAMILY_QUERIES)
def test_each_family_query_reads_only_the_sources_asked_for(name):
    with contract.connect(seeded_url()) as c:
        found = getattr(queries, name)(c, ["fake"])
        assert {str(r["resident_id"]) for r in found} == set(RESIDENTS) if name != "family_hidden" \
            else {str(r["resident_id"]) for r in found} >= {ALPHA, CHARLIE}
        assert getattr(queries, name)(c, ["sim"]) == []


# ---------- the page itself ----------

def test_nothing_yet_is_said_plainly(base, page, fresh):
    change("truncate residents cascade")
    assert check_family(page, base, {}) == {"family-notice": 1, "empty": 1}
    assert only(page, "empty").inner_text() == "No residents yet."


def test_words_and_names_are_shown_as_text_never_run(base, page, fresh):
    bad = "<b>x</b><script>window.ran=1</script>"
    change("update residents set first_name = %s where id = %s", bad, DELTA)
    change("update family_recipients set name = %s where resident_id = %s", bad, ALPHA)
    change("update family_prefs set family_name = %s where resident_id = %s", bad, ALPHA)
    set_note(ALPHA, {k: ([bad] if isinstance(v, list) else bad)
                     for k, v in sections_for("x").items()}, bad)
    check_family(page, base, SEEDED_MODES)
    assert page.evaluate("window.ran || 0") == 0 and page.locator("main b, main script").count() == 0


def test_the_page_is_linked_from_home_and_keeps_the_banner(base, page):
    assert page.goto(base + "/").status == 200
    page.get_by_role("link", name="Family update preview", exact=True).click()
    page.wait_for_url(base + "/family")
    assert page.inner_text("h1") == "Family update preview"
    banner = only(page, "mode-banner")
    assert banner.inner_text() == "FAKE DATA"
    assert banner.evaluate("e => getComputedStyle(e).backgroundColor") == "rgb(198, 40, 40)"
    assert page.evaluate(UNSEEN_TEXT) == []


def test_looking_and_refused_posts_write_to_no_table(base, page, fresh):
    before = every_table()
    assert before["family_updates"] and before["family_update_status"]
    assert page.goto(base + "/family").status == 200
    assert fetch(base + "/family", "POST", None)[0] == 405
    after = every_table()
    assert [n for n in before if before[n] != after[n]] == []


@pytest.mark.parametrize("where,error,status,words", [
    ("family_notes", RuntimeError, 500, "That did not work. Try again shortly."),
    ("family_notes", psycopg.OperationalError, 503,
     "Cannot read the database. Try again shortly."),
])
def test_an_error_page_holds_only_its_words(page, monkeypatch, where, error, status, words):
    seeded_url()

    def broken(*args):
        raise error("detail-that-must-not-show")

    monkeypatch.setattr(queries, where, broken)
    response = in_process_quiet().get("/family")
    assert response.status_code == status
    page.set_content(response.text)
    assert_whole_page(page, ["Something went wrong", words])
    assert only(page, "error-banner").inner_text() == words
    assert only(page, "mode-banner").inner_text() == "FAKE DATA"
    assert "detail-that-must-not-show" not in response.text


# ---------- the cases C4's first review found missing: when unsure, withhold ----------

MONDAY = dt.date(2026, 11, 30)


def passes(text, hidden=(), said=()):
    """One note holding only this story."""
    note = {"week_of": MONDAY, "subject": "Your week", "sections": {"story": text}}
    return family.passes(note, [{"day": MONDAY, "text": s} for s in said], list(hidden))


# ---------- part of something private ----------

AIDE = "between us, I don't like the new aide."
HIP = "Sore right hip since late November"


@pytest.mark.parametrize("kept,text", [
    (AIDE, "She does not care for the new aide."),
    (AIDE, "A word about the aide."),
    (HIP, "Ask about her hip."),
    (HIP, "Both hips came up."),
    (HIP, "It has been that way since November."),
    ("Her sister has cancer", "Her sister’s cancer came up."),
    ("Mary Ann Smith", "Mary called on Sunday."),
    ("Will", "Will came by."),
], ids=["part of a sentence", "one word of a sentence", "part of a fact", "plural",
        "a date from a fact", "curly possessive", "part of a name", "a name that is also a verb"])
def test_part_of_something_private_is_withheld(kept, text):
    assert not passes(text, hidden=[kept])


@pytest.mark.parametrize("text", [
    "We spoke on 7 of 7 days this week.", "Ask what she is reading.",
    "She told me about the garden, and it was a good one.", "The annual show."])
def test_small_words_shared_with_a_secret_do_not_withhold(text):
    assert passes(text, hidden=[AIDE, HIP, "She told me about it this week", "Ann"])


# ---------- finding words ----------

WITHHELD_WORDS = [
    "score", "scored", "scoring", "flagged", "flagging", "trended", "trending", "unhealthy",
    "memories", "forgotten", "forgetful", "forgetting", "declines", "confusing", "asleep",
    "sleepless", "pains", "pained", "painfully", "painkillers", "alerted", "scammed", "scammer",
    "diagnostic", "cognition", "Alzheimer's", "symptomatic", "risky", "risks", "worry",
    "worries", "worrying", "fall", "falls", "fell", "fallen", "falling", "medications",
    "medicine", "medical", "meds", "pills", "doctor", "hospital", "ill", "illness", "sick",
    "hurt", "ached", "headache", "sore", "injury", "surgery", "dizzy", "depressed", "anxious"]
FINE_WORDS = ["painting", "painted", "painter", "Paint", "fellow", "waterfall", "flagstone",
              "scarf", "pillow", "I'll", "will", "remembered", "caught"]


@pytest.mark.parametrize("word", WITHHELD_WORDS)
def test_every_form_of_a_finding_word_is_withheld(word):
    assert not passes(f"She said it, {word}, and more.")


@pytest.mark.parametrize("word", FINE_WORDS)
def test_ordinary_words_are_not_findings(word):
    assert passes(f"Ask about the {word} today.")


def test_no_finding_word_on_the_seeded_week_even_beside_punctuation(base, page):
    """The locked case looks for words with spaces around them; this one does not."""
    assert page.goto(base + "/family").status == 200
    said = " ".join(e.inner_text() for e in seen(page, "email")
                    ).lower().replace("not medical information", "")
    assert "herbert" in said
    words = set(re.findall(r"\w+", said))
    assert sorted(words & set(FINDINGS + [w.lower() for w in WITHHELD_WORDS])) == []


# ---------- quotes ----------

HERS = ["I hated it, truly.", "The blue kettle sang.", "I don’t mind the rain."]


@pytest.mark.parametrize("text", [
    'She said "I hate".', 'She said "ate".', 'She said "I don".', 'She said "".',
    "She said 'the red kettle'.", "She said ‘the red kettle’.",
    "She said 'I hate'.", "She said 'The blue kettle sang.", "She said ‘blue kettle.",
    "The blue kettle sang,' she said.", "She said «the red kettle».",
    "She said „the red kettle“.", "She said `the red kettle`.",
    "\"The blue kettle sang.\" Then 'the red kettle'.",
], ids=["cut mid word", "inside a word", "half a contraction", "empty", "single, never said",
        "curly single, never said", "single, cut mid word", "single left open",
        "curly single left open", "single never opened", "angle marks", "low marks", "backticks",
        "second quote false"])
def test_a_quote_that_is_not_surely_hers_is_withheld(text):
    assert not passes(text, said=HERS)


@pytest.mark.parametrize("text", [
    'She said "I hated it".', "She said 'blue kettle'.", "She said ‘I hated it, truly.’",
    "She said 'I don't mind the rain.'", 'She said "I don\'t mind".',
    "Ask about her sister's garden and the Smiths' kettle."])
def test_her_own_words_and_apostrophes_pass(text):
    assert passes(text, said=HERS)


# ---------- a note in the wrong shape ----------

BAD = [("a number", {"story": 5}), ("an object", {"story": {"a": "b"}}),
       ("a list of numbers", {"joys": [1, 2]}), ("a list in a list", {"joys": [["x"]]}),
       ("a true", {"days_line": True}), ("a zero", {"days_line": 0}),
       ("an unknown part", {"extra": 3}), ("a list", ["x"]), ("a word", "x"), ("a number", 7)]


@pytest.mark.parametrize("sections", [b[1] for b in BAD], ids=[b[0] for b in BAD])
def test_a_note_in_the_wrong_shape_withholds_only_that_note(base, page, fresh, sections):
    bad = sections if not isinstance(sections, dict) else sections_for("Apple") | sections
    set_note(ALPHA, bad)
    check_family(page, base, SEEDED_MODES, withheld={ALPHA})
    never_in_html(page, ["Apple"])


def test_a_partial_private_turn_withholds_the_page_note(base, page, fresh):
    said_in("c101", private=True, text="My neighbour owes me fifty dollars.")
    set_note(ALPHA, sections_for("Apple") | {"people": ["Her neighbour came by."]})
    check_family(page, base, SEEDED_MODES, withheld={ALPHA})
    never_in_html(page, ["neighbour", "Apple"])


# ---------- re-cased, re-punctuated, reordered or re-formed fragments ----------

LOAN = "My neighbor José borrowed money and hasn't paid it back."


@pytest.mark.parametrize("kept,text", [
    (AIDE, "THE NEW AIDE."),
    (AIDE, "Aide... new?"),
    (AIDE, "The aide is new-ish."),
    (AIDE, "Both aides came up."),
    (LOAN, "Money, borrowed!"),
    (LOAN, "Someone was borrowing."),
    (LOAN, "She mentioned the neighbor's visit."),
    (LOAN, "Jose stopped by."),
    (LOAN, "A talk about paying."),
    ("She is moving to Ohio", "Ask about the move."),
    ("He gambles online", "Gambling came up."),
    (HIP, "Hip, right?"),
], ids=["upper case", "order and punctuation", "hyphen", "plural of one word", "order",
        "another ending", "possessive", "accent dropped", "pay and paying", "move and moving",
        "gamble and gambling", "reordered fact"])
def test_a_changed_fragment_of_something_private_is_withheld(kept, text):
    assert not passes(text, hidden=[kept])


# ---------- C4's second and third review findings, folded in 2026-12-16 ----------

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
    assert not passes(text, said=HERS)


@pytest.mark.parametrize("text", [
    "She said 'He said 'the red kettle''.",
    "She said s'the red kettle'.",
    "red's'",
    "She said 'the Smiths' kettle'.",
    "She said 'the red kettle's'.",
    "She said the Smiths'red kettles'.",
], ids=["nested", "after an s", "apostrophe pair after s", "possessive-looking close",
        "closing after s", "apostrophe pair after s words"])
def test_nested_or_misplaced_single_quotes_are_withheld(text):
    assert not passes(text, said=HERS)


@pytest.mark.parametrize("text", [
    "She said 'blue kettle' at the Smiths' house.",
    "Ask about her sister's garden and the Smiths' kettle.",
], ids=["quote and plural possessive", "possessives only"])
def test_a_plural_possessive_beside_a_quote_is_not_a_quote(text):
    assert passes(text, said=HERS)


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


ALERT = dict(id=fid("e903"), resident_id=ALPHA, level="same_day", kind="wrong_memory",
             source="judge", status="closed",
             excerpt=[{"turn_no": 1, "speaker": "resident", "text": "Velvet Lantern"}],
             companion_said="Cobalt Anchor", created_at="2026-12-01T12:00:00+00:00")
FLAG = dict(id=fid("f902"), resident_id=ALPHA, status="reviewed", metrics={},
            excerpts=[{"call_id": str(fid("c101")), "turn_no": 7, "quote": "Velvet Badge"}],
            summary="Copper Signet")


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


def test_a_flags_excerpt_and_summary_are_among_the_hidden_text(fresh):
    add("clinician_flags", **FLAG)
    with contract.connect(seeded_url()) as c:
        hidden = [r["text"] for r in queries.family_hidden(c, ["fake"])]
    assert "Velvet Badge" in hidden and "Copper Signet" in hidden


def test_a_flags_summary_withholds_the_note(base, page, fresh):
    add("clinician_flags", **FLAG)
    set_note(ALPHA, sections_for("Apple") | {"people": ["About the copper signet."]})
    check_family(page, base, SEEDED_MODES, withheld={ALPHA})
    never_in_html(page, ["copper", "Apple"])


def test_a_flags_excerpt_withholds_the_note(base, page, fresh):
    add("clinician_flags", **FLAG)
    set_note(ALPHA, sections_for("Apple") | {"people": ["About the velvet badge."]})
    check_family(page, base, SEEDED_MODES, withheld={ALPHA})
    never_in_html(page, ["velvet", "Apple"])
