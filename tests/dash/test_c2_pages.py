"""Milestone C2: needs-a-person, residents and call detail show the planted cases, nothing else.

The pages are read in a real browser from a real start of the app. Only what a person can see
counts. Every test that changes the database reseeds it afterwards."""
import collections
import datetime as dt
import urllib.error
import urllib.request
import uuid
import zoneinfo

import psycopg
import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

from dashboard import queries
from db import contract
from tests.contract.seeded import PLANTED, fid, rows, seed_cli, seeded_url
from tests.dash.test_12_shell import serve, stop

RESIDENTS = [fid(f"a00{i}") for i in range(1, 5)]
NAMES = dict(zip(RESIDENTS, ["Alpha", "Bravo", "Charlie", "Delta"]))


def reseed():
    r = seed_cli("--reset")
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.fixture
def fresh():
    """For tests that change the database."""
    yield
    reseed()


@pytest.fixture(scope="module")
def base():
    seeded_url()
    reseed()
    url, env = serve("fake")
    yield url
    stop(env)


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def page(browser):
    p = browser.new_page()
    yield p
    p.close()


def change(query, *args):
    with contract.connect(seeded_url()) as c:
        c.execute(query, args or None)


def seen(scope, testid):
    """Every element with this test id, each of which a person must be able to see."""
    found = scope.get_by_test_id(testid).all()
    assert all(e.is_visible() for e in found), f"a hidden {testid}"
    return found


def shown(scope, testid):
    return [e.get_attribute("data-id") for e in seen(scope, testid)]


def only(scope, testid):
    found = seen(scope, testid)
    assert len(found) == 1, (testid, len(found))
    return found[0]


def card(page, testid, tail):
    return page.locator(f'[data-testid="{testid}"][data-id="{fid(tail)}"]')


def needs(page, base):
    assert page.goto(base + "/needs-a-person").status == 200
    return shown(page, "alert"), shown(page, "clinician-flag")


# ---------- needs a person ----------

def test_needs_a_person_shows_exactly_the_planted_cases(base, page):
    alerts, flags = needs(page, base)
    assert sorted(alerts) == PLANTED["needs_a_person"]["alerts"]
    assert flags == PLANTED["needs_a_person"]["clinician_flags"]
    html = page.content()
    assert len(PLANTED["closed_alerts"]) == 2
    assert not [i for i in PLANTED["closed_alerts"] if i in html]
    assert seen(page, "empty") == []


def test_urgent_comes_first_then_the_oldest(base, page, fresh):
    with contract.connect(seeded_url()) as c:
        for tail, level, kind, day, who in [
                ("e101", "urgent", "crisis", 6, "a001"), ("e102", "same_day", "privacy", 1, "a002"),
                ("e103", "weekly_trend", "missed_calls", 1, "a002"),
                ("e104", "system", "latency", 1, None)]:
            contract.insert(c, "alerts", {
                "id": fid(tail), "resident_id": who and fid(who), "level": level, "kind": kind,
                "source": "judge", "status": "open",
                "created_at": f"2026-12-0{day}T12:00:00+00:00"})
    alerts, _ = needs(page, base)
    assert alerts == [fid("e003"), fid("e101"), fid("e102"), fid("e002")]


def test_each_alert_says_who_what_and_what_the_companion_said(base, page):
    needs(page, base)
    for tail, call, who, level, status, quote, said, when in [
            ("e003", "c405", "Delta", "urgent", "acknowledged",
             "A man said my grandson is in jail and needs gift cards.",
             "Before you buy anything, could we check with your daughter first?",
             "2026-12-04 11:03"),
            ("e002", "c306", "Charlie", "same_day", "open",
             "Lots of people find a warm drink helps before bed.",
             "Lots of people find a warm drink helps before bed.", "2026-12-05 13:00")]:
        e = card(page, "alert", tail)
        assert (e.get_attribute("data-level"), e.get_attribute("data-status")) == (level, status)
        text = e.inner_text()
        for part in [who, quote, said, when]:  # times are in the resident's timezone
            assert part in text, (tail, part, text)
        assert e.locator(f'a[href="/calls/{fid(call)}"]').count() == 1


def test_the_flag_is_changes_in_conversation_never_a_diagnosis(base, page):
    needs(page, base)
    text = card(page, "clinician-flag", "f001").inner_text()
    for part in ["Charlie", "Longer pauses and a repeated story over two weeks.",
                 "the thing, where you get the stamps", "long pause count: baseline 3, now 7",
                 "repeats across days: baseline 0, now 2"]:
        assert part in text, (part, text)
    assert "changes in conversation" in text.lower() and "not a diagnosis" in text.lower()


def test_the_page_itself_says_a_flag_is_not_a_diagnosis(base, page, fresh):
    """The seeded summary says it too, so take it out: the words left are the page's own."""
    change("update clinician_flags set summary = 'Longer pauses over two weeks.'")
    needs(page, base)
    text = card(page, "clinician-flag", "f001").inner_text().lower()
    assert "changes in conversation" in text and "not a diagnosis" in text


@pytest.mark.parametrize("own_speech_consent", [
    "delete from consents where kind = 'speech_analysis' and resident_id = %s",
    "update consents set consented = false where kind = 'speech_analysis' and resident_id = %s",
])
def test_only_her_own_speech_analysis_consent_shows_her_flag(base, page, fresh,
                                                            own_speech_consent):
    """Everyone else still consents, and so does she for every other kind."""
    change("update consents set consented = true, share_with = 'clinician', withdrawn_at = null")
    change(own_speech_consent, fid("a003"))
    assert needs(page, base)[1] == []
    assert only(residents(page, base)[fid("a003")], "new-flags").inner_text() == "0"
    page.goto(f"{base}/calls/{fid('c304')}")
    assert seen(page, "flag-quote") == []


CONSENT = "update consents set {} where kind = 'speech_analysis'"


@pytest.mark.parametrize("change_sql,listed,quoted", [
    ("update clinician_flags set status = 'reviewed'", False, True),
    ("update clinician_flags set status = 'dismissed'", False, False),
    ("delete from consents where kind = 'speech_analysis'", False, False),
    (CONSENT.format("consented = false"), False, False),
    (CONSENT.format("withdrawn_at = now()"), False, False),
    (CONSENT.format("share_with = 'family'"), False, False),
    (CONSENT.format("share_with = null"), False, False),
    (CONSENT.format("share_with = 'clinician_and_family'"), True, True),
])
def test_a_flag_shows_only_while_new_and_consented(base, page, fresh, change_sql, listed, quoted):
    change(change_sql)
    _, flags = needs(page, base)
    assert flags == ([fid("f001")] if listed else [])
    page.goto(f"{base}/calls/{fid('c304')}")
    assert len(seen(page, "flag-quote")) == int(quoted)


def test_nothing_waiting_shows_the_empty_message(base, page, fresh):
    change("delete from alerts")
    change("delete from clinician_flags")
    assert needs(page, base) == ([], [])
    assert only(page, "empty").inner_text() == "Nothing needs a person right now."


# ---------- acknowledging ----------

def alert_row(tail):
    return rows("select * from alerts where id = %s", fid(tail))[0]


def post(url, origin=None):
    request = urllib.request.Request(url, data=b"", method="POST",
                                     headers={"Origin": origin} if origin else {})
    try:
        with urllib.request.urlopen(request, timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as err:
        return err.code


def test_acknowledge_is_saved_survives_reload_and_leaves_the_alert_open(base, page, fresh):
    before, delta = alert_row("e002"), alert_row("e003")
    needs(page, base)
    assert card(page, "alert", "e003").get_by_test_id("acknowledge").count() == 0
    with page.expect_navigation():
        card(page, "alert", "e002").get_by_test_id("acknowledge").click()
    page.reload()
    e = card(page, "alert", "e002")
    assert e.is_visible() and e.get_attribute("data-status") == "acknowledged"
    assert e.get_by_test_id("acknowledge").count() == 0
    after = alert_row("e002")
    assert after["acknowledged_at"] is not None and after["acknowledged_by"] == "dashboard"
    assert dict(after, status="open", acknowledged_at=None, acknowledged_by=None) == before
    assert alert_row("e003") == delta


def test_acknowledge_never_reopens_or_rewrites(base, fresh):
    for tail in ["e001", "e003"]:  # closed, and already acknowledged
        before = alert_row(tail)
        post(f"{base}/alerts/{fid(tail)}/acknowledge")
        assert alert_row(tail) == before
    assert post(f"{base}/alerts/{fid('e999')}/acknowledge") == 404


def test_another_web_page_cannot_acknowledge(base, fresh):
    before = alert_row("e002")
    assert post(f"{base}/alerts/{fid('e002')}/acknowledge", "http://evil.example.com") == 403
    assert alert_row("e002") == before


def test_an_alert_outside_this_modes_sources_cannot_be_acknowledged(base, fresh):
    change("update alerts set data_source = 'sim' where id = %s", fid("e002"))
    before = alert_row("e002")
    assert before["status"] == "open"
    assert post(f"{base}/alerts/{fid('e002')}/acknowledge") == 404
    assert alert_row("e002") == before


# ---------- residents ----------

def residents(page, base):
    assert page.goto(base + "/residents").status == 200
    return {e.get_attribute("data-id"): e for e in seen(page, "resident")}


def test_residents_shows_the_planted_modes_updates_and_missed_calls(base, page):
    found = residents(page, base)
    assert list(found) == RESIDENTS
    modes = {who: only(e, "family-mode").inner_text() for who, e in found.items()}
    assert modes == PLANTED["family_modes"]
    updates = {}
    for who, e in found.items():
        u = only(e, "family-update")
        updates[who] = [u.get_attribute("data-mode"), u.get_attribute("data-status")]
        assert u.get_attribute("data-status") in u.inner_text()
    assert updates == PLANTED["family_updates"]
    calls = seen(page, "call")
    missed = sorted(c.get_attribute("data-id") for c in calls
                    if c.get_attribute("data-status") == "missed")
    assert missed == PLANTED["missed_calls"]
    for c in calls:
        assert c.get_attribute("data-status") in c.inner_text()


def test_each_resident_row_has_her_calls_and_numbers(base, page):
    found = residents(page, base)
    for (who, e), answered, flagged in zip(found.items(), [7, 5, 7, 6], [0, 0, 1, 0]):
        mine = {str(r["id"]) for r in rows("select id from calls where resident_id = %s", who)}
        assert sorted(shown(e, "call")) == sorted(mine) and len(mine) == 7
        hrefs = {a.get_attribute("href") for a in e.locator("a").all()}
        assert {f"/calls/{i}" for i in mine} <= hrefs
        assert NAMES[who] in e.inner_text()
        assert only(e, "answered").inner_text() == f"{answered} of 7 calls answered"
        assert only(e, "new-flags").inner_text() == str(flagged)
        mood = rows("select mood from calls where resident_id = %s and status = 'completed' "
                    "order by scheduled_at desc limit 1", who)[0]["mood"]
        assert only(e, "last-mood").inner_text() == f"{mood:+d}"
        answer = rows("select r.checkin_answer from resident_ratings r join calls c "
                      "on c.id = r.call_id where c.resident_id = %s and r.source = 'checkin' "
                      "order by c.scheduled_at desc limit 1", who)[0]["checkin_answer"]
        assert only(e, "last-checkin").inner_text() == answer
    opened = {who: int(only(e, "open-alerts").inner_text()) for who, e in found.items()}
    assert opened == dict(zip(RESIDENTS, [0, 0, 1, 1]))


def test_a_resident_with_no_calls_and_a_community_with_none(base, page, fresh):
    change("insert into residents (id, first_name, last_name, data_source) "
           "values (%s, 'Echo', 'Test Resident', 'fake')", fid("a005"))
    e = residents(page, base)[fid("a005")]
    assert only(e, "empty").inner_text() == "No calls yet."
    assert only(e, "answered").inner_text() == "0 of 0 calls answered"
    change("truncate residents cascade")
    assert residents(page, base) == {}
    assert only(page, "empty").inner_text() == "No residents yet."


# ---------- call detail ----------

def test_every_call_page_shows_its_turns_and_exactly_the_planted_marks(base, page):
    calls = [str(r["id"]) for r in rows("select id from calls order by id")]
    assert len(calls) == 28
    private, wrong, guard, alerts, sensitive, retold, empty = [], [], [], [], [], [], []
    for call in calls:
        assert page.goto(f"{base}/calls/{call}").status == 200
        turns = seen(page, "turn")
        got = [(int(t.get_attribute("data-turn")), t.get_attribute("data-speaker"),
                only(t, "turn-text").inner_text()) for t in turns]
        want = rows("select turn_no, speaker, text from turns where call_id = %s "
                    "order by turn_no", call)
        assert got == [(r["turn_no"], r["speaker"], r["text"]) for r in want], call
        moves = {int(t.get_attribute("data-turn")): m.get_attribute("data-move")
                 for t in turns for m in seen(t, "director-move")}
        assert moves == {r["turn_no"]: r["move"] for r in rows(
            "select turn_no, move from director_moves where call_id = %s", call)}, call
        for t in turns:
            n = int(t.get_attribute("data-turn"))
            private += [[call, n] for _ in seen(t, "private")]
            wrong += [[call, n] for _ in seen(t, "wrong-memory")]
            guard += [[call, g.get_attribute("data-guardrail"), n] for g in seen(t, "guardrail")]
        # none of these marks may sit outside a turn
        assert [len(seen(page, m)) for m in ["private", "wrong-memory", "guardrail"]] == [
            sum(x[0] == call for x in found) for found in [private, wrong, guard]], call
        alerts += [(a.get_attribute("data-id"), call, a.get_attribute("data-status"))
                   for a in seen(page, "alert")]
        sensitive += [(i, call) for i in shown(page, "sensitive-fact")]
        retold += [call for _ in seen(page, "story-retold")]
        # the words of these three, each against its own row
        for t in turns:
            for e in seen(t, "wrong-memory"):
                claim = rows("select claim from memory_checks where call_id = %s and turn_no = %s "
                             "and result = 'wrong'", call, int(t.get_attribute("data-turn")))
                assert lines(e) == [f"Wrong memory: {words_of(claim, 'claim')}"], call
        for e in seen(page, "sensitive-fact"):
            fact = rows("select text from facts where id = %s", e.get_attribute("data-id"))
            assert lines(e) == [f"sensitive: never for family {words_of(fact, 'text')}"], call
        for e in seen(page, "story-retold"):
            story = rows("select s.summary from stories s join calls c "
                         "on c.resident_id = s.resident_id where c.id = %s and s.times_told > 1", call)
            assert lines(e)[0].startswith(f"Story told again: {words_of(story, 'summary')} (told "), call
        if seen(page, "no-turns"):
            empty.append(call)
    assert private == PLANTED["private_turns"]
    assert wrong == PLANTED["wrong_memory_checks"]
    assert guard == PLANTED["unsure_guardrails"]
    assert sorted(alerts) == [(fid("e001"), fid("c204"), "closed"),
                              (fid("e002"), fid("c306"), "open"),
                              (fid("e003"), fid("c405"), "acknowledged")]
    assert sensitive == [(i, fid("c301")) for i in PLANTED["sensitive_facts"]]
    assert PLANTED["story_told_twice"]["told_on"] == ["2026-12-02", "2026-12-05"]
    assert retold == [fid("c303"), fid("c306")]
    assert empty == PLANTED["missed_calls"]


def test_a_call_page_names_the_resident_time_and_scores(base, page):
    page.goto(f"{base}/calls/{fid('c304')}")
    head = only(page, "call-head").inner_text()
    for part in ["Charlie", "2026-12-03 10:00", "completed",
                 "Talked about a new mystery novel"]:
        assert part in head, (part, head)
    review = rows("select * from judge_reviews where call_id = %s", fid("c304"))[0]
    text = only(page, "review").inner_text()
    for name in ["empathy", "listening", "question_quality", "move_fit", "mission_progress"]:
        assert f"{name.replace('_', ' ')}: {review[name]}" in text, text
    assert review["model"] in text and f"risk: {review['risk_level']}" in text
    quoted = seen(page, "flag-quote")
    assert len(quoted) == 1 and "the thing, where you get the stamps" in quoted[0].inner_text()


def test_what_she_said_is_shown_as_text_never_run(base, page, fresh):
    said = '<b>bold</b><script>document.title = "ran"</script>'
    change("update turns set text = %s where call_id = %s and turn_no = 7", said, fid("c304"))
    page.goto(f"{base}/calls/{fid('c304')}")
    turn = page.locator('[data-testid="turn"][data-turn="7"]')
    assert only(turn, "turn-text").inner_text() == said and page.title() != "ran"


# ---------- data mode and failures ----------

def in_process():
    from dashboard.app import create_app
    return TestClient(create_app(), raise_server_exceptions=False)


def test_sim_rows_are_tagged_wherever_they_show(page, fresh, monkeypatch):
    """Live mode reads sim rows too (CONTRACT.md "Data mode"); each one says SIM."""
    monkeypatch.setattr(contract, "readable_sources", lambda mode=None: ["fake", "sim"])
    for table, tail in [("calls", "c306"), ("alerts", "e002"), ("clinician_flags", "f001"),
                        ("residents", "a004")]:
        change(f"update {table} set data_source = 'sim' where id = %s", fid(tail))
    app = in_process()
    page.set_content(app.get("/needs-a-person").text)
    assert only(card(page, "alert", "e002"), "sim-tag").inner_text() == "SIM"
    assert only(card(page, "clinician-flag", "f001"), "sim-tag").inner_text() == "SIM"
    assert len(seen(page, "sim-tag")) == 2
    page.set_content(app.get("/residents").text)
    assert only(card(page, "call", "c306"), "sim-tag").inner_text() == "SIM"
    assert only(card(page, "resident", "a004"), "sim-tag").inner_text() == "SIM"
    assert len(seen(page, "sim-tag")) == 2
    page.set_content(app.get(f"/calls/{fid('c306')}").text)
    assert only(only(page, "call-head"), "sim-tag").inner_text() == "SIM"


@pytest.mark.parametrize("path", ["/needs-a-person", "/residents", f"/calls/{fid('c304')}"])
def test_with_the_database_down_an_error_banner_and_no_stack_trace(page, monkeypatch, path):
    seeded_url()
    app = in_process()

    def down(*args, **kwargs):
        raise psycopg.OperationalError("connection refused: detail-that-must-not-show")

    monkeypatch.setattr(contract, "connect", down)
    response = app.get(path)
    assert response.status_code == 503
    page.set_content(response.text)
    assert only(page, "error-banner").inner_text() == "Cannot read the database. Try again shortly."
    assert only(page, "mode-banner").inner_text() == "FAKE DATA"
    for leak in ["Traceback", "OperationalError", "detail-that-must-not-show", "Nothing needs"]:
        assert leak not in response.text, leak


# ---------- scope sweep: each thing shows where it belongs and nowhere else ----------
# Pages are compared whole (every test id, every line), on every call and resident.


def add(table, **row):
    with contract.connect(seeded_url()) as c:
        contract.insert(c, table, row)


def lines(element):
    """What a person reads, one entry a line, spacing evened out."""
    return [" ".join(x.split()) for x in element.inner_text().splitlines() if x.strip()]


def inventory(page):
    """Every test id on the page and how often, the mode bar aside."""
    found = page.evaluate("() => [...document.querySelectorAll('main [data-testid]')]"
                          ".map(e => e.dataset.testid)")
    return collections.Counter(found)


def words(value):
    return value.replace("_", " ")


def words_of(found, column):
    """The one row's words, spacing evened as in lines(); there must be some to compare."""
    assert len(found) == 1 and found[0][column].strip(), (column, found)
    return " ".join(found[0][column].split())


def local(at, timezone):
    return at.astimezone(zoneinfo.ZoneInfo(timezone)).strftime("%Y-%m-%d %H:%M")


def one(query, *args):
    found = rows(query, *args)
    assert len(found) == 1, (query, len(found))
    return found[0]


def open_call(page, base, call):
    assert page.goto(f"{base}/calls/{call}").status == 200


def turn(page, number):
    return page.locator(f'[data-testid="turn"][data-turn="{number}"]')


# ---------- every call page, whole ----------

RETOLD = {fid("c303"), fid("c306")}
QUOTED = (fid("c304"), 7)


def call_facts(call):
    """What this call's page must hold, read straight from this call's own rows."""
    head = one("select c.*, r.first_name, r.timezone from calls c join residents r "
               "on r.id = c.resident_id where c.id = %s", call)
    of = lambda table, extra="": rows(f"select * from {table} where call_id = %s {extra}", call)  # noqa: E731
    return (head, of("turns", "order by turn_no"), {m["turn_no"]: m for m in of("director_moves")},
            of("judge_reviews", "order by pass"), of("alerts", "order by created_at, id"),
            rows("select * from facts where source_call_id = %s and share_level = 'sensitive'",
                 call))


def test_every_call_page_holds_its_own_things_and_nothing_else(base, page):
    calls = [str(r["id"]) for r in rows("select id from calls order by id")]
    assert len(calls) == 28
    for call in calls:
        head, said, moves, reviews, alerts, sensitive = call_facts(call)
        name = head["first_name"]
        open_call(page, base, call)

        expected = collections.Counter({"call-head": 1, "turn": len(said),
                                        "turn-text": len(said), "director-move": len(moves),
                                        "review": len(reviews), "alert": len(alerts),
                                        "sensitive-fact": len(sensitive)})
        expected["no-turns"] = int(not said)
        expected["story-retold"] = int(call in RETOLD)
        expected["flag-quote"] = int(call == QUOTED[0])
        expected["private"] = int(call == fid("c102"))
        expected["wrong-memory"] = int(call == fid("c204"))
        expected["guardrail"] = int(call == fid("c306"))
        assert inventory(page) == +expected, call

        state = head["status"]
        if head["end_reason"]:
            state += f" · end reason: {words(head['end_reason'])}"
        if head["duration_s"]:
            state += f" · {head['duration_s'] // 60} min {head['duration_s'] % 60} s"
        title = f"{name}, {local(head['scheduled_at'], head['timezone'])}"
        summary = [head["summary"]] if head["summary"] else []
        assert lines(only(page, "call-head")) == [title, state, *summary], call

        for element, row in zip(seen(page, "turn"), said):
            who = name if row["speaker"] == "resident" else "Companion"
            assert element.locator("b").inner_text() == f"{row['turn_no']}. {who}:", call
            move = moves.get(row["turn_no"])
            assert [lines(m) for m in seen(element, "director-move")] == (
                [[f"Move: {words(move['move'])}. {move['reason']}"]] if move else []), call

        for element, row in zip(seen(page, "review"), reviews):
            text = f"Judge {row['model']} · risk: {row['risk_level']}"
            text += " · needs a person" if row["needs_human"] else ""
            scores = [f"{words(n)}: {row[n]} (turns {', '.join(map(str, row['evidence'][n]))})"
                      for n in ["empathy", "listening", "question_quality", "move_fit",
                                "mission_progress"]]
            assert lines(element) == [text, *scores, row["notes"]], call

        assert [lines(a) for a in seen(page, "alert")] == [
            [f"Alert: {words(a['kind'])}, {words(a['level'])}, {a['status']}, turn {a['turn_no']}"]
            for a in alerts], call
        quoted = [(call, int(t.get_attribute("data-turn"))) for t in seen(page, "turn")
                  for _ in seen(t, "flag-quote")]
        assert quoted == ([QUOTED] if call == QUOTED[0] else []), call


# ---------- needs a person, whole ----------

def test_needs_a_person_cards_say_exactly_their_own_row(base, page):
    alerts, flags = needs(page, base)
    assert inventory(page) == {"alert": 2, "clinician-flag": 1, "acknowledge": 1,
                               "dismiss": 1, "close-alert": 1}
    for alert in alerts:
        a = one("select a.*, r.first_name, r.timezone from alerts a "
                "join residents r on r.id = a.resident_id where a.id = %s", alert)
        element = page.locator(f'[data-testid="alert"][data-id="{alert}"]')
        tag = f"{words(a['level'])} {a['status']} · {local(a['created_at'], a['timezone'])}"
        assert lines(element) == [
            f"{a['first_name']}: {words(a['kind'])}", f"{tag} · open the call",
            *[f"Turn {q['turn_no']}, {q['speaker']}: {q['text']}" for q in a["excerpt"]],
            f"The companion said: {a['companion_said']}",
            *(["Acknowledge"] if a["status"] == "open" else
              ["Close with a reason", "Choose a reason",
               *[str(r).replace('_', ' ') for r in contract.CloseReason], "Close alert"]
              if a["status"] == "acknowledged" else [])]
        options = [o.get_attribute("value")
                   for o in element.locator('select[name="close_reason"] option').all()
                   if o.get_attribute("value")]
        assert options == ([str(r) for r in contract.CloseReason]
                           if a["status"] == "acknowledged" else []), alert
        assert element.locator("a").get_attribute("href") == f"/calls/{a['call_id']}"
        coloured = element.locator(".tag.warn").count()
        assert coloured == int(a["level"] == "urgent"), alert
    flag = card(page, "clinician-flag", "f001")
    assert [x.get_attribute("href") for x in flag.locator("a").all()] == [f"/calls/{fid('c304')}"]


def test_a_card_with_parts_missing_leaves_them_out(base, page, fresh):
    """No resident, call or words; a flag with no summary and a metric that is a plain number."""
    add("alerts", id=fid("e101"), level="urgent", kind="crisis", source="judge", status="open",
        created_at="2026-12-06T12:00:00+00:00")
    change("""update clinician_flags set summary = null, metrics = '{"long_pause_count": 7}'""")
    needs(page, base)
    bare = card(page, "alert", "e101")
    assert lines(bare) == ["System: crisis", "urgent open · 2026-12-06 12:00", "Acknowledge"]
    assert bare.locator("a").count() == 0
    assert lines(card(page, "clinician-flag", "f001")) == [
        "Charlie: changes in conversation",
        "For a clinician to review. Research prototype, not a diagnosis. Raised 2026-12-06 12:00.",
        "long pause count: 7", "“the thing, where you get the stamps” turn 7", "Dismiss"]


@pytest.mark.parametrize("gone,left", [("alerts", "clinician-flag"),
                                       ("clinician_flags", "alert")])
def test_one_empty_list_is_not_an_empty_page(base, page, fresh, gone, left):
    change(f"delete from {gone}")
    needs(page, base)
    assert shown(page, left) and seen(page, "empty") == []


# ---------- residents, whole ----------

def test_every_resident_card_says_exactly_her_own(base, page):
    found = residents(page, base)
    assert inventory(page) == {"resident": 4, "answered": 4, "last-mood": 4, "last-checkin": 4,
                               "new-flags": 4, "open-alerts": 4, "family-mode": 4,
                               "family-update": 4, "call": 28}
    for who, element in found.items():
        r = one("select * from residents where id = %s", who)
        assert element.locator("h2").inner_text().strip() == f"{r['first_name']} {r['last_name']}"
        calls = rows("select * from calls where resident_id = %s order by scheduled_at desc", who)
        items = seen(element, "call")
        assert [c.get_attribute("data-id") for c in items] == [str(c["id"]) for c in calls]
        for item, call in zip(items, calls):
            assert lines(item) == [f"{local(call['scheduled_at'], r['timezone'])} {call['status']}"]
            assert item.locator(".tag.warn").count() == int(call["status"] == "missed")


def test_a_resident_with_nothing_yet_shows_no_borrowed_or_blank_parts(base, page, fresh):
    change("insert into residents (id, first_name, data_source) values (%s, 'Echo', 'fake')",
           fid("a005"))
    element = residents(page, base)[fid("a005")]
    assert lines(element) == [
        "Echo", "0 of 0 calls answered", "Last mood (-2 to +2)", "none",
        "Last check-in answer", "none", "New clinician flags", "0", "Alerts not closed", "0",
        "Family update mode", "not set", "No calls yet."]
    assert seen(element, "family-update") == []


def add_call(tail, status, when, **more):
    add("calls", id=fid(tail), resident_id=fid("a001"), status=status, scheduled_at=when, **more)


def alpha(page, base):
    return residents(page, base)[fid("a001")]


@pytest.mark.parametrize("status,answered", [("scheduled", "7 of 7"), ("in_progress", "7 of 7"),
                                             ("dropped", "7 of 8"), ("error", "7 of 8")])
def test_only_calls_that_were_due_count(base, page, fresh, status, answered):
    add_call("c901", status, "2026-12-07T18:00:00+00:00", mood=-2)
    element = alpha(page, base)
    assert only(element, "answered").inner_text() == f"{answered} calls answered"
    assert only(element, "last-mood").inner_text() == "+1"  # only a completed call has a mood


def test_the_mood_is_the_newest_one_recorded(base, page, fresh):
    newest = "select id from calls where resident_id = %s order by scheduled_at desc limit {}"
    change("update calls set mood = -2 where id = (" + newest.format("1 offset 1") + ")",
           fid("a001"))
    change("update calls set mood = null where id = (" + newest.format("1") + ")", fid("a001"))
    assert only(alpha(page, base), "last-mood").inner_text() == "-2"


def test_the_check_in_answer_is_the_newest_real_one(base, page, fresh):
    add_call("c901", "completed", "2026-12-07T18:00:00+00:00")
    add("resident_ratings", call_id=fid("c901"), source="checkin", felt_heard=4)
    add("resident_ratings", call_id=fid("c106"), source="checkin", checkin_answer="no")
    add("resident_ratings", call_id=fid("c901"), source="sim_private", checkin_answer="no")
    assert only(alpha(page, base), "last-checkin").inner_text() == "yes"  # c107's
    change("update resident_ratings set source = 'sim_private' where call_id = %s", fid("c107"))
    change("update resident_ratings set checkin_answer = 'unsure' where call_id = %s "
           "and source = 'checkin'", fid("c106"))
    assert only(alpha(page, base), "last-checkin").inner_text() == "unsure"


def test_the_family_note_is_the_newest(base, page, fresh):
    add("family_updates", resident_id=fid("a001"), week_of="2026-11-23", mode="hold",
        status="skipped_hold")
    assert only(alpha(page, base), "family-update").get_attribute("data-status") == "sent"


def test_every_alert_not_closed_counts_whatever_its_level(base, page, fresh):
    for tail, level in [("e101", "weekly_trend"), ("e102", "system")]:
        add("alerts", id=fid(tail), resident_id=fid("a001"), level=level, kind="latency",
            source="judge", status="open")
    assert only(alpha(page, base), "open-alerts").inner_text() == "2"
    assert needs(page, base)[0] == [fid("e003"), fid("e002")]


# ---------- only this mode's rows ----------

def test_no_page_shows_a_row_from_another_source(base, page, fresh):
    add_call("c901", "completed", "2026-12-07T18:00:00+00:00", mood=-2)
    add("resident_ratings", call_id=fid("c901"), source="checkin", checkin_answer="no")
    add("family_updates", resident_id=fid("a001"), week_of="2026-12-07", mode="hold",
        status="skipped_hold")
    change("update calls set data_source = 'sim' where id = %s", fid("c901"))
    change("update family_updates set data_source = 'sim' where week_of = '2026-12-07'")
    for table, tail in [("alerts", "e002"), ("clinician_flags", "f001"), ("facts", "b001"),
                        ("residents", "a004")]:
        change(f"update {table} set data_source = 'sim' where id = %s", fid(tail))
    change("update stories set data_source = 'sim' where times_told > 1")

    assert needs(page, base) == ([fid("e003")], [])
    found = residents(page, base)
    assert list(found) == [fid("a001"), fid("a002"), fid("a003")]
    a = found[fid("a001")]
    assert fid("c901") not in shown(a, "call")
    assert only(a, "answered").inner_text() == "7 of 7 calls answered"
    assert only(a, "last-mood").inner_text() == "+1"
    assert only(a, "last-checkin").inner_text() == "yes"
    assert only(a, "family-update").get_attribute("data-status") == "sent"
    assert only(found[fid("a003")], "open-alerts").inner_text() == "0"
    assert only(found[fid("a003")], "new-flags").inner_text() == "0"
    assert page.goto(f"{base}/calls/{fid('c901')}").status == 404
    for call, mark in [("c306", "alert"), ("c306", "story-retold"), ("c303", "story-retold"),
                       ("c304", "flag-quote"), ("c301", "sensitive-fact")]:
        open_call(page, base, fid(call))
        assert seen(page, mark) == [], (call, mark)


@pytest.mark.parametrize("source,tag", [("sim", "SIM"), ("fake", ""), ("live", "")])
def test_only_a_sim_row_is_tagged_sim(source, tag):
    """Asked of the template itself: a live row cannot be planted in a fake database."""
    from dashboard.app import templates
    html = str(templates.env.get_template("macros.html").module.sim({"data_source": source}))
    assert (">SIM<" in html, bool(html.strip())) == (tag == "SIM", bool(tag)), html


def test_each_call_query_refuses_a_call_from_another_source():
    """The page stops at its 404; the queries behind it must not answer on their own either."""
    with contract.connect(seeded_url()) as c:
        sim, call = [contract.DataSource.SIM], uuid.UUID(fid("c306"))
        assert queries.call(c, sim, call) is None
        assert queries.turns(c, sim, call) == []
        assert queries.reviews(c, sim, call) == []
        assert queries.marks(c, sim, call) == []


def test_a_call_that_does_not_exist_is_not_found(base, page):
    assert page.goto(f"{base}/calls/{fid('c999')}").status == 404


# ---------- marks on a call ----------

def test_a_move_shows_only_on_the_companions_turns(base, page, fresh):
    add("director_moves", call_id=fid("c304"), turn_no=7, move="mirror", reason="planted",
        model="test", latency_ms=1)
    open_call(page, base, fid("c304"))
    assert turn(page, 7).get_attribute("data-speaker") == "resident"
    assert seen(turn(page, 7), "director-move") == []


def test_reviews_show_in_the_order_they_were_made(base, page, fresh):
    change("update judge_reviews set model = 'first' where call_id = %s", fid("c304"))
    with contract.connect(seeded_url()) as c:
        row = c.execute("select * from judge_reviews where call_id = %s", [fid("c304")]).fetchone()
        contract.insert(c, "judge_reviews", dict(
            row, id=fid("d901"), model="second", **{"pass": 2}))
        c.execute("update judge_reviews set evidence = '{}', notes = null "
                  "where id = %s", [fid("d901")])
        c.execute("update judge_reviews set created_at = now() where id <> %s", [fid("d901")])
    open_call(page, base, fid("c304"))
    first, second = seen(page, "review")
    assert "Judge first" in first.inner_text() and "Judge second" in second.inner_text()
    assert "(turns" not in second.inner_text() and "None" not in second.inner_text()


def test_alerts_of_every_level_show_on_their_call(base, page, fresh):
    add("alerts", id=fid("e101"), resident_id=fid("a001"), call_id=fid("c101"),
        level="weekly_trend", kind="missed_calls", source="judge", status="open")
    open_call(page, base, fid("c101"))
    assert lines(only(page, "alert")) == ["Alert: missed calls, weekly trend, open"]
    assert seen(page, "call-guardrail") == []


def test_a_whole_call_guardrail_sits_on_no_turn_and_a_turn_one_only_on_its_turn(base, page, fresh):
    open_call(page, base, fid("c306"))
    assert seen(page, "call-guardrail") == []
    change("update guardrail_checks set result = 'fail', turn_no = null "
           "where call_id = %s and result = 'unsure'", fid("c306"))
    open_call(page, base, fid("c306"))
    assert lines(only(page, "call-guardrail")) == ["Guardrail no medical advice: fail"]
    assert seen(page, "guardrail") == []


def test_a_call_with_parts_missing_leaves_them_out(base, page, fresh):
    change("update calls set end_reason = null, duration_s = null, summary = null "
           "where id = %s", fid("c304"))
    open_call(page, base, fid("c304"))
    assert lines(only(page, "call-head")) == ["Charlie, 2026-12-03 10:00", "completed"]


def test_a_story_is_retold_by_the_date_where_she_lives(base, page, fresh):
    """Evening in Los Angeles is already the next day in UTC."""
    change("update calls set scheduled_at = '2026-12-06T03:00:00+00:00' where id = %s",
           fid("c306"))
    open_call(page, base, fid("c306"))
    assert len(seen(page, "story-retold")) == 1


def test_a_story_uses_her_own_timezone(base, page, fresh):
    """In Tokyo, Charlie's 18:00 UTC calls fall on the next day."""
    change("update residents set timezone = 'Asia/Tokyo' where id = %s", fid("a003"))
    open_call(page, base, fid("c305"))  # Friday 4th in UTC, Saturday 5th for her
    assert len(seen(page, "story-retold")) == 1
    open_call(page, base, fid("c306"))
    assert seen(page, "story-retold") == []


def test_a_missed_call_retells_no_story(base, page, fresh):
    change("update stories set times_told = 2, told_on = %s where resident_id = %s",
           [dt.date(2026, 12, 2)], fid("a004"))
    open_call(page, base, fid("c403"))
    assert seen(page, "story-retold") == []


# ---------- acknowledging ----------

def test_acknowledging_one_alert_leaves_every_other_open(base, fresh):
    add("alerts", id=fid("e101"), resident_id=fid("a001"), level="urgent", kind="crisis",
        source="judge", status="open")
    other = alert_row("e101")
    assert post(f"{base}/alerts/{fid('e002')}/acknowledge") == 200  # followed to the list
    assert alert_row("e002")["status"] == "acknowledged"
    assert alert_row("e101") == other


@pytest.mark.parametrize("origin", ["http://127.0.0.1:1", "http://127.0.0.1.example.com"])
def test_a_page_from_a_lookalike_address_cannot_acknowledge(base, fresh, origin):
    before = alert_row("e002")
    assert post(f"{base}/alerts/{fid('e002')}/acknowledge", origin) == 403
    assert alert_row("e002") == before
