"""Milestone C7: the weekly family note and its job.

The note is built by plain code from her own words, checked by its own guard (check_draft), and
every word it shows is compared here with its own database row. No model is called, so none is
used. The fixture weeks are the seeded week plus six planted weeks for each of the four residents
(28 notes), with private, sensitive and look-alike lines planted for every one.

Promises: every sentence ends in a moment id that is a real, shareable line of hers in that
week; every quote is word for word in that line; 0 words from the banned list below; private and
sensitive text never appears, whole, in part, in another form or case; the mode is the contract
function's (the job takes no mode of its own); a hold writes no note, only a skipped_hold row;
no consent or no recipient means no note; unsure means withheld; only this mode's sources and
only her own rows; viewing writes nothing, and the job never writes over a note."""
import datetime as dt
import json
import pathlib
import re
import zoneinfo

import pytest

from dashboard import family_note as fn
from db import contract
from tests.contract.seeded import fid, seed_cli, seeded_url
from tests.dash.test_c2_pages import RESIDENTS
from tests.dash.test_c3_trends import every_table

ALPHA, BRAVO, CHARLIE, DELTA = RESIDENTS
UTC = dt.UTC
SEEDED_WEEK = dt.date(2026, 11, 30)
SEEDED_NOW = dt.datetime(2026, 12, 7, 9, tzinfo=UTC)
LATER = dt.datetime(2027, 1, 20, 12, tzinfo=UTC)
NEXT_MONDAY = dt.datetime(2026, 12, 14, 9, tzinfo=UTC)
WEEKS = [dt.date(2026, 12, 7) + dt.timedelta(weeks=i) for i in range(6)]
THINGS = ["roses", "puzzle", "radio", "carving"]
MARKERS = ["zephyr", "quokka", "marmot", "tundra"]       # in each resident's private turns
COMPANION_MARKER = "quibble"                             # only ever said by the companion

# The locked banned-word list: each must be caught in every form below.
BANNED = """score flag trend pause repeat mood health memory forget forgot decline confused
cognitive dementia diagnosis symptom risk alert scam worried anxious depressed lonely sleep slept
pain ache hurt sore injury fall fell ill sick medicine medication pill doctor nurse hospital
cancer stroke tripped dizzy surgery died dying death clinician""".split()
ENDED = {"flag": ["flags", "flagged", "flagging"], "scam": ["scams", "scammed"],
         "pill": ["pills"], "hurt": ["hurts", "hurting"], "fall": ["falls", "falling"],
         "score": ["scores", "scored", "scoring"], "alert": ["alerts", "alerted"],
         "forget": ["forgets", "forgetting", "forgotten"], "pause": ["pauses", "paused", "pausing"],
         "sleep": ["sleeps", "sleeping", "sleepless"], "doctor": ["doctors"], "sick": ["sickness"]}
PLAIN_WORDS = ["garden", "tomatoes", "porch", "roses", "illustration", "hillside", "painting",
               "stroll", "falcon", "tea", "Herbert", "lighthouse", "scarecrow", "lake"]


# ---------- the banned list ----------

def banned_variants(word):
    return [word, word.upper(), word.title(), f"({word})", f"so-{word}!", f"{word}.", f"“{word},”",
            word[:2] + "​" + word[2:], f"it was {word} today"]


@pytest.mark.parametrize("word", BANNED)
def test_every_banned_word_is_caught_in_every_form(word):
    for form in banned_variants(word) + ENDED.get(word, []) + [w.upper() for w in ENDED.get(word, [])]:
        assert fn.banned_hits(f"She said {form} to me"), form
    assert word in fn.banned_entries()[0] | {p for p in fn.banned_entries()[1]} or any(
        word.startswith(p) for p in fn.banned_entries()[1]), word


def test_ordinary_words_are_not_banned():
    text = "The garden had tomatoes and roses by the porch. A stroll, an illustration, a hillside."
    assert fn.banned_hits(text) == []
    for word in PLAIN_WORDS:
        assert fn.banned_hits(f"We saw the {word} today") == [], word


# ---------- the guard, on a small world ----------

CALL = "fa4e0000-0000-0000-0000-00000000c999"
L1 = "Six little green ones, and I've named the biggest one Herbert."
L2 = "Lily called, she made the swim team, can you believe it."
LINES = {(CALL, 1): L1, (CALL, 2): L2, (CALL, 3): "Will came by for coffee, lovely man.",
         (CALL, 4): "I slept badly and it was a lovely day."}
MOMENTS = [{"id": "m1", "call_id": CALL, "turn_no": 1, "quote": L1, "kind": "joy", "people": [],
            "nudge_ok": False},
           {"id": "m2", "call_id": CALL, "turn_no": 2, "quote": L2, "kind": "people",
            "people": ["Lily"], "nudge_ok": False}]
HIDDEN = ["between us, I don't like the new aide.", "Will Harris owes her forty dollars",
          "He is dying", "Sore hip", "Dan", "the thing, where you get the stamps"]
GOOD = {"week_sentence": "Here are a few moments from her week. [m1][m2]",
        "joys": [f'One moment from her week: "{L1}" [m1]'],
        "story": None,
        "people": [f'She talked about Lily, her granddaughter: "{L2}" [m2]'],
        "talk_about": [f'Something to ask her about: "{L2}" [m2]'],
        "gentle_note": "She spoke of missing someone, so a call or a photo could be a lovely "
                       "surprise. [m2]",
        "days_line": "We spoke on 7 of 7 days this week."}


USUAL = object()


def guard(sections=USUAL, moments=USUAL, lines=USUAL, hidden=USUAL, names=USUAL, days=(7, 7)):
    return fn.check_draft(GOOD if sections is USUAL else sections,
                          MOMENTS if moments is USUAL else moments, LINES if lines is USUAL else lines,
                          HIDDEN if hidden is USUAL else hidden,
                          {"Lily"} if names is USUAL else names, days)


def with_(**changes):
    return {**GOOD, **changes}


def test_the_guard_passes_a_good_draft_and_an_empty_one():
    assert guard() == []
    assert guard({}) == []
    assert guard(with_(week_sentence=None, joys=None, people=None, talk_about=None,
                       gentle_note=None)) == []


BAD = {
    "a sentence with no id": with_(joys=[f'One moment from her week: "{L1}"']),
    "text after the last id": with_(joys=[f'One moment from her week: "{L1}" [m1] and more']),
    "an id with no sentence": with_(joys=["[m1]"]),
    "an id nobody has": with_(joys=[f'One moment from her week: "{L1}" [m9]']),
    "an id of a bad form": with_(joys=[f'One moment from her week: "{L1}" [x1]']),
    "a half id": with_(joys=[f'One moment from her week: "{L1}" [m1']),
    "an id inside the words": with_(joys=[f'One [m1] moment from her week: "{L1}"']),
    "two sentences under one id": with_(gentle_note="She called. She smiled. [m2]"),
    "one of two sentences untagged": with_(gentle_note="She called. [m2] She smiled."),
    "a quote with a word changed": with_(joys=[f'One moment: "{L1.replace("green", "red")}" [m1]']),
    "a quote in the wrong case": with_(joys=[f'One moment: "{L1.upper()}" [m1]']),
    "a quote with a word added": with_(joys=[f'One moment: "{L1[:-1]} today." [m1]']),
    "a quote cut with dots": with_(joys=['One moment: "Six little green ones ... Herbert." [m1]']),
    "a quote of another moment": with_(joys=[f'One moment: "{L2}" [m1]']),
    "a quote in curly marks": with_(joys=[f"One moment: “{L1}” [m1]"]),
    "a quote left open": with_(joys=[f'One moment: "{L1} [m1]']),
    "an empty quote": with_(joys=['One moment: "" [m1]']),
    "a quote of a line she never said": with_(joys=['One moment: "I love it here." [m1]']),
    "a banned word outside a quote": with_(gentle_note="She slept well, so a call may help. [m2]"),
    "a banned word in capitals": with_(gentle_note="She had some PAIN, so a call may help. [m2]"),
    "a finding word": with_(week_sentence="Her mood trend was steady. [m1]"),
    "a private word": with_(gentle_note="She does not like the aide. [m2]"),
    "part of a private name": with_(gentle_note="Will came by for tea. [m2]"),
    "another form of a private word": with_(gentle_note="She thought of someone who died. [m2]"),
    "a private word in another case": with_(gentle_note="Her HIP was lovely. [m2]"),
    "a private name": with_(gentle_note="Dan came by. [m2]"),
    "a flagged quote's word": with_(gentle_note="She went for the stamps. [m2]"),
    "a name that is not hers": with_(people=[f'She talked about Zed, her friend: "{L2}" [m2]']),
    "a moment naming someone not hers": None,
    "a days line with the wrong number": with_(days_line="We spoke on 6 of 7 days this week."),
    "a days line with more answered": with_(days_line="We spoke on 8 of 7 days this week."),
    "a days line with other words": with_(days_line="We spoke on 7 of 7 days, a good week."),
    "a days line as a list": with_(days_line=["We spoke on 7 of 7 days this week."]),
    "a list as a string": with_(joys=f'One moment: "{L1}" [m1]'),
    "a string as a list": with_(story=[f'She looked back on this: "{L1}" [m1]']),
    "a number in a list": with_(joys=[1]),
    "none in a list": with_(joys=[None]),
    "a dict in a list": with_(joys=[{"a": 1}]),
    "an empty sentence": with_(joys=[""]),
    "an extra section": {**GOOD, "diagnosis": "A finding. [m1]"},
}


@pytest.mark.parametrize("name", [k for k, v in BAD.items() if v is not None])
def test_the_guard_refuses_each_bad_draft(name):
    assert guard(BAD[name]), name


def test_the_guard_refuses_a_moment_that_names_someone_not_hers():
    moments = [dict(MOMENTS[0], people=["Zed"]), MOMENTS[1]]
    assert guard(moments=moments)


@pytest.mark.parametrize("sections", [None, [], "a note", 7, [GOOD], {"joys": {}}],
                         ids=lambda x: type(x).__name__)
def test_a_note_of_the_wrong_shape_is_refused_not_crashed_on(sections):
    assert guard(sections)


@pytest.mark.parametrize("moments", [
    None, "m1", {}, [None], [{}], [{"id": "m1"}], [dict(MOMENTS[0], id="1")],
    [dict(MOMENTS[0], quote="")], [dict(MOMENTS[0], quote=L1.lower())],
    [dict(MOMENTS[0], turn_no=99)], [dict(MOMENTS[0], call_id="fa4e0000-0000-0000-0000-000000000000")],
    [MOMENTS[0], dict(MOMENTS[1], id="m1")], [dict(MOMENTS[0], quote=None)]],
    ids=lambda x: type(x).__name__ + str(x)[:30])
def test_a_moment_that_is_not_a_real_line_of_hers_is_refused(moments):
    assert guard(moments=moments)


def test_a_moment_whose_line_is_not_hers_to_share_is_refused():
    lines = {k: v for k, v in LINES.items() if k != (CALL, 1)}   # a private or companion line
    assert guard(lines=lines)


@pytest.mark.parametrize("hidden_line, text", [
    ("Will Harris owes her money", "Will came by"),                    # a part of a name
    ("Will Harris owes her money", "WILL CAME BY"),                    # another case
    ("Will Harris owes her money", "HARRIS stopped in"),
    ("He is dying", "someone who died"),                              # another form
    ("He is dying", "she thought about death"),
    ("She is moving to Boston", "a move to Boston"),
    ("Her sore hip", "the hip"),                                      # a part
    ("Her sore hip", "SORE"),
    ("Dan, her boyfriend", "her boyfriend came"),
    ("between us, I don't like the new aide.", "The aides were kind"),
    ("owes forty dollars", "She owes him"),
    ("the stamps", "The Stamps"),
], ids=lambda x: x[:24])
def test_private_text_is_found_whole_in_part_in_other_forms_and_case(hidden_line, text):
    assert fn.leaks(text, [hidden_line]), (hidden_line, text)


@pytest.mark.parametrize("hidden_line, text", [
    ("Will Harris owes her money", "The garden is lovely"),
    ("He is dying", "Lily called about the swim team"),
    ("Her sore hip", "A lovely day on the porch"),
    ("", "anything at all"), ("   ", "anything at all"),
])
def test_unrelated_text_does_not_leak(hidden_line, text):
    assert not fn.leaks(text, [hidden_line])


def test_nothing_hidden_means_nothing_found():
    assert not fn.leaks("Will came by", [])


# ---------- the fixture weeks ----------

def plant(c):
    people = {}
    for rid in RESIDENTS:
        people[rid] = [r["name"] for r in c.execute(
            "select name from people where resident_id = %s and share_level = 'share' "
            "order by name", [rid]).fetchall()]
    for i, rid in enumerate(RESIDENTS):
        for table, row in (
                ("facts", {"category": "history", "text": f"Owes Will Harris forty dollars ({i})",
                           "confidence": 0.9, "share_level": "private",
                           "first_seen_at": dt.datetime(2026, 11, 1, tzinfo=UTC),
                           "last_confirmed_at": dt.datetime(2026, 11, 1, tzinfo=UTC)}),
                ("episodes", {"happened_on": dt.date(2026, 11, 2), "text": "He is dying slowly",
                              "importance": 3, "share_level": "sensitive"}),
                ("people", {"name": "Dan", "relationship": "boyfriend", "share_level": "private",
                            "tone": "warm"})):
            contract.insert(c, table, {"resident_id": rid, "data_source": "fake", **row})
        for w, monday in enumerate(WEEKS):
            for d in range(7):
                day = dt.datetime.combine(monday + dt.timedelta(d), dt.time(17), tzinfo=UTC)
                missed = d not in (2, 4) and (w + d + i) % 6 == 0
                call = contract.insert(c, "calls", {
                    "resident_id": rid, "data_source": "fake", "scheduled_at": day,
                    "status": "missed" if missed else "completed"})
                if missed:
                    continue
                said = [f"The {THINGS[i]} on day {w}{d} was lovely and I enjoyed it."]
                if d % 2 == 0 and people[rid]:
                    said.append(f"{people[rid][d % len(people[rid])]} called about the "
                                f"{THINGS[i]} and it was good to hear.")
                if d == 2:
                    said.append(f"We drove to the lake once in {1950 + w}, and it was wonderful.")
                if d == 4:
                    said.append("I miss my sister on Sundays.")
                said += {1: ["Will came by with flowers, lovely man."],
                         3: ["I thought of someone who died years ago, lovely."],
                         5: ["Dan brought tea, lovely."],
                         6: ['She said "come in" and it was lovely.', "  ", "“quoted” lovely"]
                         }.get(d, [])
                said += [f"between us, I told {MARKERS[i]} about it.", "I slept badly last night.",
                         "Um, I was out for a while.", " ".join(["lovely"] * 60)]
                no = 0
                for text in said:
                    no += 1
                    private = text.startswith("between us")
                    contract.insert(c, "turns", {
                        "call_id": call["id"], "turn_no": 2 * no - 1, "speaker": "resident",
                        "text": text, "started_ms": 0, "ended_ms": 1000, "private": private})
                    contract.insert(c, "turns", {
                        "call_id": call["id"], "turn_no": 2 * no, "speaker": "companion",
                        "text": f"How is the {COMPANION_MARKER} today?", "started_ms": 0,
                        "ended_ms": 1000, "private": False})


@pytest.fixture(scope="module")
def world():
    with contract.connect(seeded_url()) as c:
        plant(c)
    yield
    r = seed_cli("--reset")
    assert r.returncode == 0, r.stdout + r.stderr


class sandbox:
    """A connection whose changes are rolled back, so no test leaves the database changed."""
    def __enter__(self):
        self.c = contract.connect(seeded_url())
        return self.c

    def __exit__(self, *exc):
        self.c.rollback()
        self.c.close()


def stub(monkeypatch, mode, calls=None):
    def fake(conn, resident_id, now=None):
        if calls is not None:
            calls.append((str(resident_id), now))
        return mode(resident_id) if callable(mode) else contract.UpdateMode(mode)
    monkeypatch.setattr(contract, "family_update_mode", fake)


def week_lines(c, rid, monday, sources=("fake",)):
    """Independent of the job: her words not said in private, in answered calls that week."""
    return {(str(r["call_id"]), r["turn_no"]): r["text"] for r in c.execute(
        "select t.call_id, t.turn_no, t.text from turns t join calls k on k.id = t.call_id "
        "join residents r on r.id = k.resident_id where r.id = %s and k.data_source = any(%s) "
        "and k.status = 'completed' and t.speaker = 'resident' and not t.private "
        "and (k.scheduled_at at time zone coalesce(r.timezone, 'UTC'))::date between %s and %s",
        [rid, list(sources), monday, monday + dt.timedelta(days=6)])}


def week_days(c, rid, monday, now, sources=("fake",)):
    r = c.execute(
        "select count(distinct d) filter (where status = 'completed') as a, count(distinct d) as t "
        "from (select (k.scheduled_at at time zone coalesce(r.timezone, 'UTC'))::date as d, k.status "
        "from calls k join residents r on r.id = k.resident_id where r.id = %s "
        "and k.data_source = any(%s) and k.scheduled_at <= %s) x where d between %s and %s",
        [rid, list(sources), now, monday, monday + dt.timedelta(days=6)]).fetchone()
    return r["a"], r["t"]


PATTERNS = {"joys": re.compile(r'One moment from her week: "(?P<q>.+)"'),
            "talk_about": re.compile(r'Something to ask her about: "(?P<q>.+)"'),
            "story": re.compile(r'She looked back on this: "(?P<q>.+)"'),
            "people": re.compile(r'She talked about (?P<n>\w+), her (?P<rel>.+): "(?P<q>.+)"')}
WEEK_SENTENCE = "Here are a few moments from her week."
GENTLE = "She spoke of missing someone, so a call or a photo could be a lovely surprise."
NOTE_KEYS = ["week_sentence", "joys", "story", "people", "talk_about", "gentle_note", "days_line"]


def banned_in(text):
    found = []
    for tok in re.findall(r"[a-z]+", text.lower()):
        for w in BANNED:
            if tok == w or (len(w) >= 4 and tok.startswith(w[:max(4, len(w) - 2)])):
                found.append(tok)
    return found


def assert_note_is_her_own(c, result, monday, now, mode):
    """Every word of the note against its own database rows, written without the job's help."""
    row, rid = result["row"], result["resident_id"]
    lines = week_lines(c, rid, monday)
    shared = {r["name"]: r["relationship"] for r in c.execute(
        "select name, relationship from people where resident_id = %s and share_level = 'share'",
        [rid])}
    sections = row["sections"]
    assert list(sections) == NOTE_KEYS
    refs = {(m["call_id"], m["turn_no"]): m for m in row["moment_refs"]}
    assert len(refs) == len(row["moment_refs"]) and len({m["id"] for m in row["moment_refs"]}) == len(refs)
    for m in row["moment_refs"]:
        assert re.fullmatch(r"m\d+", m["id"]) and lines[(m["call_id"], m["turn_no"])].strip() == m["quote"]
        assert set(m) == {"id", "call_id", "turn_no", "quote", "kind", "people", "nudge_ok"}
        assert set(m["people"]) <= set(shared)
    quotes = {m["quote"] for m in refs.values()}
    shown, used = [], set()
    for key in NOTE_KEYS:
        value = sections[key]
        for text in value if isinstance(value, list) else [value] if value else []:
            shown.append(text)
            if key == "days_line":
                a, t = week_days(c, rid, monday, now)
                assert text == f"We spoke on {a} of {t} days this week." and row["days_spoken"] == a
            elif key == "week_sentence":
                assert text == WEEK_SENTENCE
            elif key == "gentle_note":
                assert text == GENTLE
                used |= {m["quote"] for m in refs.values() if m["nudge_ok"]}
            else:
                found = PATTERNS[key].fullmatch(text)
                assert found, text
                assert found["q"] in quotes and '"' not in found["q"]
                used.add(found["q"])
                if key == "people":
                    assert shared[found["n"]] == found["rel"] and found["n"] in found["q"]
    assert used == quotes
    assert row["body_md"] == "\n\n".join(shown) and shown
    assert "[m" not in row["body_md"] and "[m" not in json.dumps(sections)
    assert not banned_in(row["body_md"] + " " + row["subject"]), banned_in(row["body_md"])
    assert row["subject"] == "Your week" and row["status"] == "draft"
    assert row["mode"] == str(mode) and row["week_of"] == monday and row["data_source"] == "fake"
    assert row["guardrail_result"] in ("pass", "redrafted", "template_fallback")
    if mode == "quiet":
        assert not any(sections[k] for k in ("week_sentence", "story", "people", "gentle_note"))
        assert len(sections["joys"] or []) <= 2
    flat = json.dumps(row, default=str).lower()
    for secret in MARKERS + [COMPANION_MARKER, "harris", "forty", "dying", "dan", "boyfriend",
                             "come in", "slept", "hip"]:
        assert not re.search(rf"\b{secret}\b", flat), secret
    assert not re.search(r"[“”]", row["body_md"])          # her curly-marked line "quoted" never appears
    unsaid = {r["text"] for r in c.execute(
        "select text from turns where private or speaker = 'companion'")}
    for text in row["body_md"].split("\n\n"):       # a private or companion line is never quoted
        assert not any(line in text for line in unsaid if line.strip())


def run(c, monday, now, **kw):
    return fn.run_week(c, monday, now, sources=["fake"], **kw)


def test_twenty_eight_notes_from_fixture_weeks_say_only_what_her_rows_say(world, monkeypatch):
    notes = 0
    with sandbox() as c:
        for monday in [SEEDED_WEEK, *WEEKS]:
            now = SEEDED_NOW if monday == SEEDED_WEEK else LATER
            for mode in ("normal", "quiet"):
                stub(monkeypatch, mode)
                for r in run(c, monday, now):
                    assert r["outcome"] == "drafted", (monday, r["resident_id"], r["outcome"])
                    assert_note_is_her_own(c, r, monday, now, mode)
                    if mode == "normal":
                        notes += 1
    assert notes == 28


def test_a_planted_week_is_a_full_note_not_a_fallback(world, monkeypatch):
    stub(monkeypatch, "normal")
    with sandbox() as c:
        for monday in WEEKS:
            for i, r in enumerate(run(c, monday, LATER)):
                row = r["row"]
                assert row["guardrail_result"] in ("pass", "redrafted"), (monday, i, row["sections"])
                s = row["sections"]
                assert s["week_sentence"] == WEEK_SENTENCE and 1 <= len(s["joys"]) <= 3
                assert s["story"] and s["gentle_note"] == GENTLE and s["talk_about"]
                assert any(m["nudge_ok"] for m in row["moment_refs"])
                assert len(row["moment_refs"]) <= 10


def test_the_hold_writes_no_note_and_a_quiet_week_is_short(world, monkeypatch):
    with sandbox() as c:
        stub(monkeypatch, "hold")
        for r in run(c, WEEKS[0], LATER):
            assert r["outcome"] == "held" and r["row"]["status"] == "skipped_hold"
            assert r["row"]["mode"] == "hold"
            assert all(r["row"].get(k) is None for k in
                       ("subject", "body_md", "sections", "moment_refs", "guardrail_result"))
        stub(monkeypatch, "quiet")
        for r in run(c, WEEKS[0], LATER):
            s = r["row"]["sections"]
            assert [k for k, v in s.items() if v] == ["joys", "talk_about", "days_line"]
            assert len(s["joys"]) == 2


# ---------- the mode ----------

def test_the_mode_is_what_the_contract_function_says_for_that_resident(world, monkeypatch):
    seen = []
    order = {rid: m for rid, m in zip(RESIDENTS, ["hold", "normal", "quiet", "normal"])}
    stub(monkeypatch, lambda rid: order[str(rid)], seen)
    with sandbox() as c:
        found = run(c, WEEKS[1], LATER)
    assert {str(r["resident_id"]): r["row"]["mode"] for r in found} == order
    assert sorted(x[0] for x in seen) == sorted(RESIDENTS) and all(x[1] == LATER for x in seen)


def test_the_seeded_week_has_the_planted_modes_from_the_real_function(world):
    expected = {ALPHA: "normal", BRAVO: "normal", CHARLIE: "quiet", DELTA: "hold"}
    with sandbox() as c:
        found = {str(r["resident_id"]): r for r in run(c, SEEDED_WEEK, SEEDED_NOW)}
    assert {k: str(v["mode"]) for k, v in found.items()} == expected
    assert found[DELTA]["outcome"] == "held" and found[DELTA]["row"]["status"] == "skipped_hold"
    for rid in (ALPHA, BRAVO):
        assert found[rid]["row"]["mode"] == "normal"
    assert found[CHARLIE]["row"]["mode"] == "quiet"
    assert found[ALPHA]["row"]["sections"]["days_line"] == "We spoke on 7 of 7 days this week."
    assert found[BRAVO]["row"]["sections"]["days_line"] == "We spoke on 5 of 7 days this week."
    assert found[CHARLIE]["row"]["sections"]["days_line"] == "We spoke on 7 of 7 days this week."


def test_a_resident_with_an_urgent_alert_is_held_and_the_first_note_after_a_hold_is_quiet(world):
    with sandbox() as c:
        c.execute("insert into alerts (resident_id, level, kind, source, status, data_source, created_at) "
                  "values (%s, 'urgent', 'crisis', 'live_check', 'open', 'fake', %s)",
                  [BRAVO, SEEDED_NOW - dt.timedelta(days=2)])
        found = {str(r["resident_id"]): r for r in run(c, SEEDED_WEEK, SEEDED_NOW)}
        assert found[BRAVO]["outcome"] == "held"
        c.execute("delete from alerts where resident_id = %s and level = 'urgent' "
                  "and created_at > %s", [BRAVO, SEEDED_NOW - dt.timedelta(days=3)])
        c.execute("insert into family_updates (resident_id, week_of, mode, status, data_source) "
                  "values (%s, '2026-12-14', 'hold', 'skipped_hold', 'fake')", [BRAVO])
        later = {str(r["resident_id"]): r for r in run(c, dt.date(2026, 12, 21), LATER)}
        assert str(later[BRAVO]["mode"]) == "quiet"


# ---------- consent and recipients ----------

def test_no_consent_or_no_recipient_means_no_note(world):
    cases = {
        "withdrawn": "update consents set withdrawn_at = now() where resident_id = %s and kind = 'family_update'",
        "not consented": "update consents set consented = false where resident_id = %s and kind = 'family_update'",
        "clinician only": "update consents set share_with = 'clinician' where resident_id = %s and kind = 'family_update'",
        "no row": "delete from consents where resident_id = %s and kind = 'family_update'",
    }
    with sandbox() as c:
        for name, query in cases.items():
            c.execute("savepoint s")
            c.execute(query, [ALPHA])
            found = {str(r["resident_id"]): r for r in run(c, SEEDED_WEEK, SEEDED_NOW)}
            assert found[ALPHA]["outcome"] == "no-consent" and found[ALPHA]["row"] is None, name
            assert found[BRAVO]["row"], name
            c.execute("rollback to savepoint s")
        c.execute("update family_recipients set active = false where resident_id = %s", [BRAVO])
        assert {str(r["resident_id"]): r["outcome"] for r in run(c, SEEDED_WEEK, SEEDED_NOW)
                }[BRAVO] == "no-recipient"
        c.execute("delete from family_recipients where resident_id = %s", [CHARLIE])
        assert {str(r["resident_id"]): r["outcome"] for r in run(c, SEEDED_WEEK, SEEDED_NOW)
                }[CHARLIE] == "no-recipient"


def test_a_consent_for_calls_alone_is_not_consent_for_the_family(world):
    with sandbox() as c:
        c.execute("delete from consents where resident_id = %s and kind = 'family_update'", [ALPHA])
        c.execute("insert into consents (resident_id, kind, consented, share_with, consented_at) "
                  "values (%s, 'calls', true, 'clinician_and_family', now()) "
                  "on conflict (resident_id, kind) do update set consented = true, "
                  "share_with = 'clinician_and_family', withdrawn_at = null", [ALPHA])
        assert {str(r["resident_id"]): r["outcome"] for r in run(c, SEEDED_WEEK, SEEDED_NOW)
                }[ALPHA] == "no-consent"


# ---------- nothing private, from the database ----------

def test_private_and_look_alike_lines_never_reach_any_note(world, monkeypatch):
    stub(monkeypatch, "normal")
    with sandbox() as c:
        for monday in WEEKS:
            for r in run(c, monday, LATER):
                text = r["row"]["body_md"].lower()
                for word in ("will", "someone who", "died", "dan", "boyfriend", "come in", "quoted",
                             "zephyr", "quokka", "marmot", "tundra", "quibble", "slept", "um"):
                    assert not re.search(rf"\b{word}\b", text), (word, r["resident_id"], monday)
                assert not fn.leaks(r["row"]["body_md"], fn.hidden_of(c, r["resident_id"], ["fake"]))


def test_the_seeded_private_and_sensitive_lines_stay_out(world, monkeypatch):
    stub(monkeypatch, "normal")
    with sandbox() as c:
        for r in run(c, SEEDED_WEEK, SEEDED_NOW):
            text = r["row"]["body_md"].lower()
            for word in ("aide", "hip", "sleep", "slept", "stamps", "glasses", "mystery thing"):
                assert word not in text, (word, r["resident_id"])


def test_a_flagged_or_alerted_line_is_left_out_even_if_she_said_it_in_the_open(world, monkeypatch):
    stub(monkeypatch, "normal")
    with sandbox() as c:
        for rid, text in ((CHARLIE, "The stamps at the office are lovely."),
                          (DELTA, "A man called about gift cards, lovely.")):
            call = c.execute("select id from calls where resident_id = %s and status = 'completed' "
                             "order by scheduled_at limit 1", [rid]).fetchone()["id"]
            c.execute("insert into turns (call_id, turn_no, speaker, text, started_ms, ended_ms) "
                      "values (%s, 101, 'resident', %s, 0, 1)", [call, text])
        found = {str(r["resident_id"]): r for r in run(c, SEEDED_WEEK, SEEDED_NOW)}
        assert "stamps" not in found[CHARLIE]["row"]["body_md"].lower()
        assert "gift card" not in found[DELTA]["row"]["body_md"].lower()


def test_a_private_person_and_a_sensitive_fact_hide_a_line_in_any_case(world, monkeypatch):
    stub(monkeypatch, "normal")
    with sandbox() as c:
        call = c.execute("select id from calls where resident_id = %s and status = 'completed' "
                         "order by scheduled_at limit 1", [ALPHA]).fetchone()["id"]
        c.execute("insert into facts (resident_id, category, text, confidence, share_level, data_source, "
                  "first_seen_at, last_confirmed_at) values (%s, 'health', 'Takes Zolpidem at night', "
                  "0.9, 'sensitive', 'fake', now(), now())", [ALPHA])
        for no, text in enumerate(["ZOLPIDEM after supper was lovely.", "Zolpidems are lovely.",
                                   "A lovely evening with Peterson."], 101):
            c.execute("insert into turns (call_id, turn_no, speaker, text, started_ms, ended_ms) "
                      "values (%s, %s, 'resident', %s, 0, 1)", [call, no, text])
        c.execute("insert into people (resident_id, name, relationship, share_level, data_source) "
                  "values (%s, 'Peterson', 'neighbor', 'private', 'fake')", [ALPHA])
        r = {str(x["resident_id"]): x for x in run(c, SEEDED_WEEK, SEEDED_NOW)}[ALPHA]
        text = r["row"]["body_md"].lower()
        assert "zolpidem" not in text and "peterson" not in text and "neighbor" not in text


# ---------- sources, residents and weeks ----------

def test_only_this_modes_sources_and_only_her_own_rows(world, monkeypatch):
    stub(monkeypatch, "normal")
    with sandbox() as c:
        assert fn.run_week(c, WEEKS[0], LATER, sources=["sim"]) == []
        assert fn.run_week(c, WEEKS[0], LATER, sources=["live"]) == []
        before = {str(r["resident_id"]): r["row"] for r in run(c, SEEDED_WEEK, SEEDED_NOW)}
        c.execute("update calls set data_source = 'sim' where id = %s", [fid("c101")])
        c.execute("update calls set data_source = 'sim' where id = %s", [fid("c105")])
        after = {str(r["resident_id"]): r["row"] for r in run(c, SEEDED_WEEK, SEEDED_NOW)}
        assert before[ALPHA]["sections"]["days_line"] == "We spoke on 7 of 7 days this week."
        assert after[ALPHA]["sections"]["days_line"] == "We spoke on 5 of 5 days this week."
        for m in after[ALPHA]["moment_refs"]:
            assert m["call_id"] not in (fid("c101"), fid("c105"))
        assert all(after[r] == before[r] for r in (BRAVO, CHARLIE))
        both = {str(r["resident_id"]): r for r in fn.run_week(c, SEEDED_WEEK, SEEDED_NOW,
                                                              sources=["fake", "sim"])}
        assert both[ALPHA]["row"]["sections"]["days_line"] == "We spoke on 7 of 7 days this week."


def test_one_resident_job_makes_one_note_and_never_another_residents_words(world, monkeypatch):
    stub(monkeypatch, "normal")
    with sandbox() as c:
        for i, rid in enumerate(RESIDENTS):
            found = fn.run_week(c, WEEKS[2], LATER, sources=["fake"], resident_id=rid)
            assert [str(r["resident_id"]) for r in found] == [rid]
            body = found[0]["row"]["body_md"]
            assert THINGS[i] in body
            assert not any(t in body for j, t in enumerate(THINGS) if j != i)


def test_a_week_holds_only_its_own_days(world, monkeypatch):
    stub(monkeypatch, "normal")
    with sandbox() as c:
        for i, monday in enumerate(WEEKS):
            body = run(c, monday, LATER)[0]["row"]["body_md"]
            days = re.findall(r"on day (\d+) was", body)
            assert all(d.startswith(str(i)) for d in days)
            year = re.findall(r"in (\d{4})", body)
            assert all(y == str(1950 + i) for y in year)


def test_calls_still_to_come_are_not_counted(world, monkeypatch):
    stub(monkeypatch, "normal")
    with sandbox() as c:
        wed = dt.datetime.combine(WEEKS[0], dt.time(23), tzinfo=UTC) + dt.timedelta(days=2)
        found = run(c, WEEKS[0], wed)      # through Wednesday
        a, t = week_days(c, ALPHA, WEEKS[0], wed)
        assert t == 3
        assert found[0]["row"]["sections"]["days_line"] == f"We spoke on {a} of 3 days this week."


def test_a_late_evening_call_belongs_to_her_own_date(world, monkeypatch):
    stub(monkeypatch, "normal")
    with sandbox() as c:
        c.execute("update residents set timezone = 'America/Los_Angeles' where id = %s", [ALPHA])
        # the planted calls are 17:00 UTC; move Monday's to 03:00 UTC Tuesday, still Monday there
        c.execute("update calls set scheduled_at = %s where id = (select id from calls where "
                  "resident_id = %s and scheduled_at = %s)", [dt.datetime(2026, 12, 8, 3, tzinfo=UTC),
                                                              ALPHA, dt.datetime(2026, 12, 7, 17, tzinfo=UTC)])
        zone = zoneinfo.ZoneInfo("America/Los_Angeles")
        assert dt.datetime(2026, 12, 8, 3, tzinfo=UTC).astimezone(zone).date() == WEEKS[0]
        found = run(c, WEEKS[0], LATER, resident_id=ALPHA)[0]
        a, t = week_days(c, ALPHA, WEEKS[0], LATER)
        assert found["row"]["sections"]["days_line"] == f"We spoke on {a} of {t} days this week."


# ---------- empty and odd input ----------

def test_a_week_with_no_calls_gives_no_note_and_no_crash(world, monkeypatch):
    stub(monkeypatch, "normal")
    with sandbox() as c:
        for r in run(c, dt.date(2026, 1, 5), SEEDED_NOW):
            assert r["outcome"] == "empty" and r["row"] is None


def test_a_week_of_only_missed_calls_says_so_without_moments(world, monkeypatch):
    stub(monkeypatch, "normal")
    with sandbox() as c:
        c.execute("update calls set status = 'missed' where resident_id = %s and scheduled_at >= %s "
                  "and scheduled_at < %s", [ALPHA, WEEKS[0], WEEKS[1]])
        r = run(c, WEEKS[0], LATER, resident_id=ALPHA)[0]
        assert r["row"]["sections"] == {**dict.fromkeys(NOTE_KEYS), "days_line": "We spoke on 0 of 7 days this week."}
        assert r["row"]["moment_refs"] == [] and r["row"]["guardrail_result"] == "template_fallback"


def test_odd_lines_make_no_moment_and_no_crash(world, monkeypatch):
    stub(monkeypatch, "normal")
    odd = ["", " ", "\n\t", "Hm.", "x" * 5000, "She said \"hi\" and left.", "it’s ‘odd’",
           "​​", "<script>alert(1)</script> lovely", "a \" b", "100% lovely & 'quoted' day"]
    with sandbox() as c:
        call = c.execute("select id from calls where resident_id = %s and status = 'completed' "
                         "order by scheduled_at limit 1", [BRAVO]).fetchone()["id"]
        for no, text in enumerate(odd, 201):
            c.execute("insert into turns (call_id, turn_no, speaker, text, started_ms, ended_ms) "
                      "values (%s, %s, 'resident', %s, 0, 1)", [call, no, text])
        r = {str(x["resident_id"]): x for x in run(c, SEEDED_WEEK, SEEDED_NOW)}[BRAVO]
        assert r["outcome"] == "drafted"
        body = r["row"]["body_md"]
        for bad in ("<script", "x" * 50, "odd"):
            assert bad not in body
        assert not re.search(r"\bhi\b", body)
        assert not re.search(r"[“”]", body)
        assert_note_is_her_own(c, r, SEEDED_WEEK, SEEDED_NOW, "normal")


def test_a_failed_guard_falls_back_to_the_days_line_or_withholds(world, monkeypatch):
    stub(monkeypatch, "normal")
    with sandbox() as c:
        monkeypatch.setattr(fn, "pick_moments", lambda *a: [
            {"id": "m1", "call_id": CALL, "turn_no": 1, "quote": "made up", "kind": "joy",
             "people": [], "nudge_ok": False}])
        r = run(c, SEEDED_WEEK, SEEDED_NOW, resident_id=ALPHA)[0]
        assert r["row"]["guardrail_result"] == "template_fallback"
        assert r["row"]["moment_refs"] == [] and "made up" not in r["row"]["body_md"]
        assert r["row"]["sections"]["days_line"] == "We spoke on 7 of 7 days this week."
        monkeypatch.setattr(fn, "check_draft", lambda *a: ["no"])
        r = run(c, SEEDED_WEEK, SEEDED_NOW, resident_id=ALPHA)[0]
        assert r["outcome"] == "withheld" and r["row"] is None


# ---------- writing ----------

def test_viewing_writes_nothing(world, monkeypatch):
    before = every_table()
    with contract.connect(seeded_url()) as c:
        for mode in ("normal", "hold"):
            stub(monkeypatch, mode)
            run(c, WEEKS[0], LATER)
        run(c, SEEDED_WEEK, SEEDED_NOW)
    assert every_table() == before


def test_the_job_writes_only_family_updates_and_what_it_writes_is_what_it_showed(world):
    with sandbox() as c:
        tables = {t: c.execute(f'select count(*) as n from "{t}"').fetchone()["n"] for t in
                  [r["tablename"] for r in c.execute(
                      "select tablename from pg_tables where schemaname = 'public'")]}
        found = {str(r["resident_id"]): r for r in run(c, WEEKS[0], NEXT_MONDAY, write=True)}
        for t, n in tables.items():
            now_n = c.execute(f'select count(*) as n from "{t}"').fetchone()["n"]
            assert now_n == n + (4 if t == "family_updates" else 0), t
        for rid, r in found.items():
            stored = c.execute("select * from family_updates where resident_id = %s and week_of = %s",
                               [rid, WEEKS[0]]).fetchone()
            for key, value in r["row"].items():
                assert stored[key] == value or str(stored[key]) == str(value), (rid, key)
            assert stored["status"] in ("draft", "skipped_hold") and stored["sent_at"] is None
        assert {k: (str(v["mode"]), v["row"]["status"]) for k, v in found.items()} == {
            ALPHA: ("normal", "draft"), BRAVO: ("normal", "draft"), CHARLIE: ("quiet", "draft"),
            DELTA: ("quiet", "draft")}   # Delta's first note after a hold is quiet


def test_a_note_already_there_is_never_written_over_and_a_second_run_changes_nothing(world):
    with sandbox() as c:
        first = c.execute("select * from family_updates order by id").fetchall()
        found = run(c, SEEDED_WEEK, SEEDED_NOW, write=True)
        assert {r["outcome"] for r in found} == {"exists"} and all(r["row"] is None for r in found)
        assert c.execute("select * from family_updates order by id").fetchall() == first
        run(c, WEEKS[0], NEXT_MONDAY, write=True)
        second = c.execute("select * from family_updates order by id").fetchall()
        again = run(c, WEEKS[0], NEXT_MONDAY, write=True)
        assert {r["outcome"] for r in again} == {"exists"}
        assert c.execute("select * from family_updates order by id").fetchall() == second


def test_a_row_for_the_wrong_mode_or_source_is_refused_on_write(world, monkeypatch):
    with sandbox() as c:
        monkeypatch.setattr(contract, "data_mode", lambda mode=None: contract.DataSource.SIM)
        with pytest.raises(contract.DataModeError):
            run(c, WEEKS[0], LATER, write=True)


# ---------- the entry point and the rules of the module ----------

def test_the_job_checks_the_data_mode_before_anything_else(monkeypatch):
    order = []

    def refuse():
        order.append("mode")
        raise contract.DataModeError("wrong database")

    monkeypatch.setattr(contract, "assert_data_mode", refuse)
    monkeypatch.setattr(contract, "connect", lambda *a, **k: order.append("connect"))
    with pytest.raises(contract.DataModeError):
        fn.main([])
    assert order == ["mode"]


def test_no_model_is_called_and_no_mode_is_chosen_by_the_module():
    source = pathlib.Path(fn.__file__).read_text()
    for word in ("litellm", "groq", "ollama", "openai", "anthropic", "httpx", "requests", "urllib",
                 "socket", "smtp", "API_KEY", "os.environ", "os.getenv"):
        assert word.lower() not in source.lower(), word
    assert "family_update_mode" in source and "family_update_status" not in source
    assert "UpdateMode.NORMAL" not in source.split("def draft_sections")[0].split("# ---------- the guard")[0]


def test_the_banned_list_is_a_file_next_to_the_module_and_holds_every_locked_word():
    path = pathlib.Path(fn.__file__).with_name("banned_words.txt")
    entries = {line.strip() for line in path.read_text().splitlines()
               if line.strip() and not line.startswith("#")}
    for word in BANNED:
        assert word in entries or any(e.endswith("*") and word.startswith(e[:-1]) for e in entries), word


# ---------- cases added by the sweep (TEST-CHANGE 2026-12-15): each one kills a planted break ----------

@pytest.mark.parametrize("hidden_line, text", [
    ("Her collection", "She collected stamps"),          # one word is the start of the other
    ("Her gardening club", "the gardener came"),
    ("May owes her money", "May came by"),               # a name that is also a plain word
])
def test_a_shared_word_start_and_a_name_that_is_a_plain_word_both_leak(hidden_line, text):
    assert fn.leaks(text, [hidden_line]), (hidden_line, text)


@pytest.mark.parametrize("hidden_line, text", [
    ("Her cat", "a catalog arrived"),                    # a start under four letters is no match
    ("She may owe money", "It may rain"),                # "may" in lower case is a plain word
])
def test_a_short_start_and_a_plain_word_do_not_leak(hidden_line, text):
    assert not fn.leaks(text, [hidden_line]), (hidden_line, text)


@pytest.mark.parametrize("shut, open_", [("“", "”"), ("«", "»"), ("＂", "＂"), ("″", "″"), ("‘", "’")])
def test_a_quote_in_any_non_plain_quote_marks_is_refused_even_when_nothing_else_is_wrong(shut, open_):
    assert guard({"joys": [f"One moment: {shut}little green ones{open_} [m1]"]}) != []
    assert guard({"joys": ['One moment: "little green ones" [m1]']}) == []      # the same, plain marks


@pytest.mark.parametrize("sentence", ["She called, then smiled. and waved. [m2]",
                                      "She called! and smiled. [m2]",
                                      "Did she call? and smile. [m2]"])
def test_two_sentences_under_one_id_are_refused_even_when_the_second_starts_in_lower_case(sentence):
    assert guard(with_(gentle_note=sentence)) != []
    assert guard(with_(gentle_note="She called, then smiled and waved. [m2]")) == []


def test_two_moments_with_one_id_are_refused_even_when_only_one_is_cited():
    sections = {"joys": [f'One moment: "{L1}" [m1]']}
    assert guard(sections, MOMENTS) == []
    assert guard(sections, [MOMENTS[0], dict(MOMENTS[0])]) != []     # a copy of the same moment, same id


def plant_turn(c, text, private, no=901):
    call = c.execute("select id from calls where resident_id = %s and status = 'completed' "
                     "order by scheduled_at limit 1", [ALPHA]).fetchone()["id"]
    c.execute("insert into turns (call_id, turn_no, speaker, text, started_ms, ended_ms, private) "
              "values (%s, %s, 'resident', %s, 0, 1, %s)", [call, no, text, private])
    return call


def test_her_lines_leave_out_her_private_turns_and_keep_the_open_ones(world):
    with sandbox() as c:
        call = plant_turn(c, "Planted private line about nothing special", True, 901)
        plant_turn(c, "Planted open line about the garden", False, 903)
        lines = fn.her_lines(c, [{"id": call, "status": "completed"}])
        assert "Planted private line about nothing special" not in lines.values()
        assert "Planted open line about the garden" in lines.values()


def test_what_is_hidden_holds_her_private_turns_and_the_flag_quotes_and_summary(world):
    with sandbox() as c:
        plant_turn(c, "Planted private line about nothing special", True, 901)
        plant_turn(c, "Planted open line about the garden", False, 903)
        c.execute("insert into clinician_flags (resident_id, metrics, excerpts, summary, data_source) "
                  "values (%s, '{}'::jsonb, %s::jsonb, 'Planted flag summary text', 'fake')",
                  [ALPHA, json.dumps([{"quote": "Planted flagged quote text"}])])
        hidden = fn.hidden_of(c, ALPHA, ["fake"])
        for text in ("Planted private line about nothing special", "Planted flagged quote text",
                     "Planted flag summary text"):
            assert text in hidden, text
        assert "Planted open line about the garden" not in hidden


def moments_of(texts, hidden=(), names=()):
    lines = {(CALL, i): t for i, t in enumerate(texts, 1)}
    return fn.pick_moments(lines, [{"id": CALL, "day": dt.date(2026, 12, 7)}], list(hidden),
                           dict.fromkeys(names, "friend"))


def test_one_wording_makes_one_moment_even_in_another_case_or_spacing():
    assert len(moments_of(["The roses are lovely today", "the  ROSES are lovely today",
                           "The roses are lovely today"])) == 1
    assert len(moments_of(["The roses are lovely today", "The tulips are lovely today"])) == 2


def test_no_more_than_ten_moments_are_picked():
    colours = "amber coral ivory olive plum sand teal gold jade lime navy pink rust sage wine aqua " \
              "beige cream denim ebony fawn grape honey khaki lilac".split()
    assert len(colours) == 25
    found = moments_of([f"The {x} flower bloomed by the porch today" for x in colours])
    assert len(found) == 10 and [m["id"] for m in found] == [f"m{i}" for i in range(1, 11)]


def test_a_line_with_plain_double_quote_marks_is_not_a_moment():
    assert moments_of(['She said "come in" and it was lovely today']) == []
    assert len(moments_of(["She said come in and it was lovely today"])) == 1


def test_only_lines_of_three_to_thirty_words_are_moments():
    word_lines = {n: " ".join(["roses"] * n) for n in (1, 2, 3, 30, 31, 60)}
    assert {n: len(moments_of([t])) for n, t in word_lines.items()} == {1: 0, 2: 0, 3: 1, 30: 1, 31: 0, 60: 0}


@pytest.mark.parametrize("word", ["scammers", "trending", "risked", "scorers", "alerting", "flagged",
                                  "sleepers", "pauses", "forgetting", "hurting"])
def test_a_banned_word_is_found_under_an_ending_it_was_not_listed_with(word):
    assert fn.banned_hits(f"She spoke of {word} again"), word


def test_a_word_that_only_looks_like_a_banned_one_is_not_caught_under_an_ending():
    assert fn.banned_hits("The scarecrows and the flagstones and the trendy hats were lovely") == []
