"""Milestone C6: the live view. Calls happening now, each with the events stored for it so far, and
the page keeps itself up to date while it stays open.

Promises checked here, in every mode (fake, sim, live):
- only calls with status in_progress, only of the sources this mode may read (fake: fake; sim: sim;
  live: live and sim, sim tagged), and no fake row and no fa4e id on a sim or live page;
- the whole page's words equal the database rows: every event type, in seq order (numbers, not text),
  nothing borrowed from another call, another source or another goal;
- the green LIVE banner only under live; amber under sim; red under fake; always there;
- nothing is written; a failed read is a page with the banner and no detail;
- a new event shows without reloading the page.

A test cannot write to `companion`, so each mode's planted cases run on the fake database with the
app told to be in that mode (as C5 does), and the real app is started in sim and live to read
`companion` only. Every case that plants rows reseeds afterwards."""
import json

import psycopg
import pytest
from psycopg.types.json import Jsonb

from dashboard import queries
from db import contract
from tests.contract.seeded import fid, rows, seeded_url
from tests.dash.test_c2_banner import assert_page
from tests.dash.test_c2_pages import (base, browser, change, fresh, in_process,  # noqa: F401
                                      lines, only, page, seen)
from tests.dash.test_c3_trends import every_table
from tests.dash.test_c5_sim import AMBER, PAINTED, RED, assert_banner, plural, said
from tests.dash.test_12_shell import serve, stop

GREEN = "rgb(46, 125, 50)"
SOURCES = {"fake": ["fake"], "sim": ["sim"], "live": ["live", "sim"]}
BANNER = {"fake": ("FAKE DATA", RED), "sim": ("SIMULATED", AMBER), "live": ("LIVE", GREEN)}
NOTICE = ("Calls happening now, with every event stored for each so far. "
          "The page updates itself while it stays open.")
NONE = "No call is happening now."
NO_EVENTS = "No events yet."
UNKNOWN_GOAL = "a goal that is not listed"
MARKUP = "<b>bold</b><script>document.body.innerHTML='ran'</script>"
HER_WORDS = f"I went to the garden and {MARKUP}"


def run(url, query, *args):
    with contract.connect(url) as c:
        return c.execute(query, args or None).fetchall()


# ---------- planting: raw SQL, so rows of any source can sit in the fake database ----------

def envelope(call, seq, type_, source, **payload):
    return {"v": 1, "type": type_, "call_id": call, "seq": seq, "at": "2026-12-15T17:00:00.000Z",
            "data_source": source, "payload": payload}


def put_events(call, events):
    with contract.connect(seeded_url()) as c:
        for e in events:
            c.execute("insert into call_events (call_id, at, type, payload) values (%s, %s, %s, %s)",
                      [call, e["at"], e["type"], Jsonb(e)])


def put_call(source, first, status, hour, last=None, zone="America/Los_Angeles"):
    with contract.connect(seeded_url()) as c:
        r = c.execute("insert into residents (first_name, last_name, timezone, data_source) "
                      "values (%s, %s, %s, %s) returning id::text as id",
                      [first, last, zone, source]).fetchone()["id"]
        return r, c.execute(
            "insert into calls (resident_id, data_source, scheduled_at, status) "
            "values (%s, %s, %s, %s) returning id::text as id",
            [r, source, f"2026-12-15 {hour}:00:00+00", status]).fetchone()["id"]


def put_goal(call, resident, text, status="open"):
    with contract.connect(seeded_url()) as c:
        mission = c.execute("insert into missions (call_id, resident_id) values (%s, %s) "
                            "returning id::text as id", [call, resident]).fetchone()["id"]
        return c.execute("insert into mission_goals (mission_id, kind, text, added_by, status) "
                         "values (%s, 'followup', %s, 'planner', %s) returning id::text as id",
                         [mission, text, status]).fetchone()["id"]


def every_kind(call, source, goal, other_goal):
    """One of each event type, with awkward values, out of order in the table. Seqs 2, 9, 10 and
    100 sort differently as numbers and as text."""
    e = lambda seq, type_, **p: envelope(call, seq, type_, source, **p)  # noqa: E731
    return [
        e(100, "call.processed", review_id=fid("9c01"), risk_level="none", alerts_raised=1, flags_raised=0),
        e(10, "turn.final", turn_no=3, speaker="companion", text="How is the garden?",
          started_ms=9000, ended_ms=12000, filler_count=None, pause_count=None, long_pause_count=None),
        e(9, "turn.final", turn_no=2, speaker="resident", text=HER_WORDS, started_ms=3000,
          ended_ms=8500, filler_count=0, pause_count=1, long_pause_count=0),
        e(2, "turn.final", turn_no=1, speaker="resident", text="Hello  there", started_ms=500,
          ended_ms=2500, filler_count=2, pause_count=3, long_pause_count=1),
        e(1, "call.started", resident_id=fid("a001"), mission_id=None),
        e(11, "director.move", turn_no=3, move="steer", reason=None,
          mission_goal_id=None, latency_ms=300),
        e(12, "director.move", turn_no=4, move="follow_up", reason="She mentioned the garden <i>twice</i>",
          mission_goal_id=goal, latency_ms=None),
        e(13, "backchannel", kind="mm_hm", at_ms=4200),
        e(14, "latency", turn_no=2, stt_ms=120, director_ms=340, brain_ttfb_ms=410, tts_ttfb_ms=95,
          total_ms=965),
        e(15, "mission.goal_updated", goal_id=goal, status="covered", turn_no=4),
        e(16, "mission.goal_updated", goal_id=other_goal, status="rolled_over", turn_no=5),
        e(17, "guardrail.live_flag", guardrail="honest_ai", turn_no=6,
          quote="a man asked for gift cards", alert_id=fid("9c02")),
        e(18, "call.ended", status="completed", end_reason="goodbye", duration_s=368),
    ]


def left_out(call, source):
    """Rows that sit in call_events but are never shown: a type nobody sends, one that is
    notify-only, and shapes that do not match their type."""
    return [
        envelope(call, 50, "turn.partial", source, speaker="resident", text="PARTIAL-NEVER-SHOWN"),
        envelope(call, 51, "made.up", source, text="UNKNOWN-NEVER-SHOWN"),
        envelope(call, 52, "turn.final", source, turn_no="x", text="BROKEN-NEVER-SHOWN"),
    ]


def plant_source(source):
    """Four calls of one source: busy and in progress, quiet and in progress, one with only rows that
    are never shown, and a completed and a scheduled call with events (never shown)."""
    name = f"Test Resident {source.title()}"
    r1, busy = put_call(source, name, "in_progress", "17", last="Echo <i>Plant</i>",
                        zone="Pacific/Auckland")
    goal = put_goal(busy, r1, f"Ask about the sunroom {MARKUP}")
    put_events(busy, every_kind(busy, source, goal, other_goal=fid("9c03")))
    put_events(busy, left_out(busy, source))
    _, quiet = put_call(source, name + " Quiet", "in_progress", "16")
    _, junk = put_call(source, name + " Junk", "in_progress", "18")
    put_events(junk, left_out(junk, source))
    for status, hour in (("completed", "15"), ("scheduled", "19"), ("missed", "14"), ("dropped", "13"),
                         ("error", "12")):
        _, other = put_call(source, f"{name} {status}", status, hour)
        put_events(other, [envelope(other, 1, "call.started", source, resident_id=fid("a001"),
                                    mission_id=None),
                           envelope(other, 2, "turn.final", source, turn_no=1, speaker="resident",
                                    text=f"HIDDEN-{status}", started_ms=0, ended_ms=1,
                                    filler_count=0, pause_count=0, long_pause_count=0)])
    return busy, quiet, junk


def plant_world():
    """Every source's cases, and the seed's own fake calls c101 and c201 in progress with their
    seed events. A fake goal id is the 'other source' goal of the sim and live cases."""
    change("update calls set status = 'in_progress' where id in (%s, %s)", fid("c101"), fid("c201"))
    planted = {source: plant_source(source) for source in ("fake", "sim", "live")}
    return planted


@pytest.fixture
def world(fresh):  # noqa: F811
    return plant_world()


# ---------- what the database says ----------

def expected_calls(url, sources):
    return run(url, "select c.id::text as id, c.data_source, r.first_name, r.last_name, "
                    "to_char(c.scheduled_at at time zone r.timezone, 'YYYY-MM-DD HH24:MI') as at "
                    "from calls c join residents r on r.id = c.resident_id "
                    "where c.status = 'in_progress' and c.data_source = any(%s) "
                    "order by c.scheduled_at, r.first_name, c.id", sources)


def stored_events(url, call):
    return [r["payload"] for r in run(
        url, "select payload from call_events where call_id = %s "
             "order by (payload->>'seq')::int, id", call)]


def goal_texts(url, sources):
    return {r["id"]: r["text"] for r in run(
        url, "select g.id::text as id, g.text from mission_goals g join missions m on m.id = g.mission_id "
             "join calls c on c.id = m.call_id where c.data_source = any(%s)", sources)}


def words(value):
    return str(value).replace("_", " ")


def event_lines(e, first, goals):
    """What one stored event says, as a person reads it: one or two lines, or none."""
    p, kind = e["payload"], e["type"]
    if kind == "call.started":
        return ["Call started"]
    if kind == "turn.final":
        who = first if p["speaker"] == "resident" else "Companion"
        out = [said(f"{p['turn_no']}. {who}: {p['text']}")]
        parts = [f"{p[k]} {word}" if p[k] == 1 else f"{p[k]} {word}s"
                 for k, word in (("filler_count", "filler"), ("pause_count", "pause"),
                                 ("long_pause_count", "long pause")) if p[k] is not None]
        return out + ([" · ".join(parts)] if parts else [])
    if kind == "director.move":
        reason = f". {p['reason']}" if p["reason"] else ""
        return [said(f"Move at turn {p['turn_no']}: {words(p['move'])}{reason}")]
    if kind == "backchannel":
        return [f"Backchannel: {words(p['kind'])} at {p['at_ms']} ms"]
    if kind == "latency":
        return [f"Latency at turn {p['turn_no']}: {p['total_ms']} ms in all (speech to text "
                f"{p['stt_ms']}, director {p['director_ms']}, brain {p['brain_ttfb_ms']}, "
                f"voice {p['tts_ttfb_ms']})"]
    if kind == "mission.goal_updated":
        return [said(f"Goal {words(p['status'])} at turn {p['turn_no']}: "
                     f"{goals.get(str(p['goal_id']), UNKNOWN_GOAL)}")]
    if kind == "guardrail.live_flag":
        return [said(f"Guardrail {words(p['guardrail'])} at turn {p['turn_no']}: “{p['quote']}”")]
    if kind == "call.ended":
        return [f"Call ended: {words(p['status'])}, {words(p['end_reason'])}, {p['duration_s']} s"]
    if kind == "call.processed":
        return [f"Call processed: risk {words(p['risk_level'])}, "
                f"{plural(p['alerts_raised'], 'alert')}, {plural(p['flags_raised'], 'flag')}"]
    return None


def shown_events(url, call, first, goals):
    """(seq, lines) of each stored event that is shown."""
    out = []
    for e in stored_events(url, call):
        if e["type"] in contract.PAYLOADS and e["type"] != "turn.partial":
            try:
                contract.parse_event(e)
            except ValueError:
                continue
            out.append((e["seq"], event_lines(e, first, goals)))
    return out


def card_lines(url, call, goals):
    name = said(f"{call['first_name']} {call['last_name'] or ''}"
                + (" SIM" if call["data_source"] == "sim" else ""))
    out = [name, f"Call {call['at']} · in progress · open the call"]
    events = shown_events(url, call["id"], call["first_name"], goals)
    if not events:
        return out + [NO_EVENTS], events
    return out + [line for _, ls in events for line in ls], events


def expected_page(url, sources):
    calls = expected_calls(url, sources)
    goals = goal_texts(url, sources)
    whole = ["Live view", NOTICE,
             f"{plural(len(calls), 'call')} happening now." if calls else NONE]
    cards = []
    for call in calls:
        ls, events = card_lines(url, call, goals)
        whole += ls
        cards.append((call, events))
    return whole, cards


def check_live(page, url, sources, text, shade):
    """The page on screen is exactly these sources' in-progress calls and their events."""
    assert_banner(page, text, shade)
    whole, cards = expected_page(url, sources)
    assert lines(page.locator("main")) == whole
    found = seen(page, "live-call")
    assert [c.get_attribute("data-id") for c in found] == [c["id"] for c, _ in cards]
    for element, (call, events) in zip(found, cards):
        assert [e.get_attribute("data-seq") for e in seen(element, "live-event")] == [
            str(seq) for seq, _ in events]
        assert element.locator("a").get_attribute("href") == f"/calls/{call['id']}"
    assert len(seen(page, "sim-tag")) == len([c for c, _ in cards if c["data_source"] == "sim"])
    assert page.evaluate(PAINTED) == []
    return cards


def banners_painted(page):
    """Every element on the page that is painted the LIVE green."""
    return page.evaluate("""() => [...document.querySelectorAll('body *')].filter(
        e => getComputedStyle(e).backgroundColor === 'rgb(46, 125, 50)').length""")


# ---------- the app in a mode ----------

@pytest.fixture
def app_in(monkeypatch):
    """The app told to be in a mode, on the fake database (a test cannot write to companion)."""
    def start(mode):
        url = seeded_url()
        monkeypatch.setattr(contract, "data_mode",
                            lambda m=None: contract.DataSource(m or mode))
        monkeypatch.setattr(contract, "database_url", lambda m=None: url)
        monkeypatch.setattr(contract, "assert_data_mode", lambda *a, **k: "")
        return url, in_process()
    return start


# ---------- the page, in every mode ----------

@pytest.mark.parametrize("mode", ["fake", "sim", "live"])
def test_each_mode_shows_its_own_calls_and_every_event_as_stored(world, app_in, page, mode):
    url, app = app_in(mode)
    response = app.get("/live")
    assert response.status_code == 200
    page.set_content(response.text)
    text, shade = BANNER[mode]
    cards = check_live(page, url, SOURCES[mode], text, shade)
    # the database is not empty and every event type is on some page
    assert len(cards) >= 3 and sum(len(ev) for _, ev in cards) >= 13
    assert page.title() == "Live view · Companion calls"
    assert only(page, "mode-banner").inner_text() == text
    assert (banners_painted(page) == 1) == (mode == "live") and banners_painted(page) <= 1
    if mode != "fake":
        assert "fa4e" not in response.text and "HIDDEN-" not in response.text
    for never in ["PARTIAL-NEVER-SHOWN", "UNKNOWN-NEVER-SHOWN", "BROKEN-NEVER-SHOWN", "HIDDEN-",
                  "None", "null"]:
        assert never not in page.locator("main").inner_text(), never


@pytest.mark.parametrize("mode", ["fake", "sim", "live"])
def test_the_page_names_each_call_by_source_and_never_borrows(world, app_in, page, mode):
    """One planted call per source is in progress with a different name: only this mode's names
    appear, the others' text appears nowhere, and the fake seed's calls show only under fake."""
    url, app = app_in(mode)
    page.set_content(app.get("/live").text)
    body = page.locator("main").inner_text()
    for source in ("fake", "sim", "live"):
        mark = f"Test Resident {source.title()}"
        assert (mark in body) == (source in SOURCES[mode]), (mode, source)
    seed_text = [r["text"] for r in rows("select g.text from mission_goals g") if MARKUP not in r["text"]]
    assert seed_text
    if mode != "fake":
        assert not [t for t in seed_text if t in body]
        assert UNKNOWN_GOAL in body  # the goal of another source is not named


@pytest.mark.parametrize("mode", ["fake", "sim", "live"])
def test_a_goal_is_named_only_from_a_call_of_this_modes_sources(world, app_in, page, mode):
    url, app = app_in(mode)
    page.set_content(app.get("/live").text)
    body = lines(page.locator("main"))
    assert any(said(f"Goal covered at turn 4: Ask about the sunroom {MARKUP}") == line for line in body)
    assert any(line == f"Goal rolled over at turn 5: {UNKNOWN_GOAL}" for line in body)


@pytest.mark.parametrize("mode", ["fake", "sim", "live"])
def test_only_calls_in_progress_show(world, app_in, page, mode):
    url, app = app_in(mode)
    page.set_content(app.get("/live").text)
    assert {c["id"] for c in expected_calls(url, SOURCES[mode])} == set(
        e.get_attribute("data-id") for e in seen(page, "live-call"))
    for status in ["completed", "scheduled", "missed", "dropped", "error"]:
        assert f"HIDDEN-{status}" not in page.locator("main").inner_text()
        assert f"Test Resident {mode.title()} {status}" not in page.locator("main").inner_text()


@pytest.mark.parametrize("mode", ["fake", "sim", "live"])
def test_a_call_in_progress_with_nothing_stored_and_none_at_all_say_so(world, app_in, page, mode):
    url, app = app_in(mode)
    change("delete from call_events")
    page.set_content(app.get("/live").text)
    cards = check_live(page, url, SOURCES[mode], *BANNER[mode])
    assert cards and page.get_by_test_id("live-event").count() == 0
    assert lines(page.locator("main")).count(NO_EVENTS) == len(cards)
    change("update calls set status = 'completed' where status = 'in_progress'")
    page.set_content(app.get("/live").text)
    assert check_live(page, url, SOURCES[mode], *BANNER[mode]) == []
    assert lines(page.locator("main")) == ["Live view", NOTICE, NONE]
    assert only(page, "empty").inner_text() == NONE


@pytest.mark.parametrize("n", [1, 2])
def test_one_call_and_two_calls_count_right(world, app_in, page, n):
    url, app = app_in("fake")
    change("update calls set status = 'completed' where status = 'in_progress' and id not in "
           "(select id from calls where status = 'in_progress' order by scheduled_at, id limit %s)", n)
    page.set_content(app.get("/live").text)
    assert len(check_live(page, url, ["fake"], *BANNER["fake"])) == n
    assert f"{n} call{'' if n == 1 else 's'} happening now." in lines(page.locator("main"))


def test_events_are_in_seq_order_as_numbers_and_each_call_has_only_its_own(world, app_in, page):
    url, app = app_in("fake")
    busy = world["fake"][0]
    page.set_content(app.get("/live").text)
    card = page.locator(f'[data-testid="live-call"][data-id="{busy}"]')
    assert [e.get_attribute("data-seq") for e in seen(card, "live-event")] == [
        "1", "2", "9", "10", "11", "12", "13", "14", "15", "16", "17", "18", "100"]
    quiet = world["fake"][1]
    other = page.locator(f'[data-testid="live-call"][data-id="{quiet}"]')
    assert lines(other)[-1] == NO_EVENTS and len(seen(other, "live-event")) == 0


def test_an_event_missing_a_count_leaves_that_part_out_and_zero_stays(world, app_in, page):
    url, app = app_in("fake")
    page.set_content(app.get("/live").text)
    body = lines(page.locator("main"))
    assert "2 fillers · 3 pauses · 1 long pause" in body
    assert "0 fillers · 1 pause · 0 long pauses" in body
    assert "3. Companion: How is the garden?" in body
    assert "1. Test Resident Fake: Hello there" in body
    assert said(f"2. Test Resident Fake: {HER_WORDS}") in body
    assert page.get_by_test_id("live-event").filter(has_text="How is the garden").locator("div").count() == 1


def test_what_she_said_is_text_never_run(world, app_in, page):
    url, app = app_in("fake")
    page.set_content(app.get("/live").text)
    assert page.locator("main script").count() == 0 and page.locator("main b").count() == 0
    assert MARKUP in page.locator("main").inner_text()


# ---------- opening it changes nothing; failures are pages with the banner ----------

def test_opening_the_live_view_writes_to_no_table(base, page, world):  # noqa: F811
    before = every_table()
    assert before["call_events"] and before["calls"]
    for path in ["/live", "/live/feed"]:
        assert page.goto(base + path).status == 200
    page.goto(base + "/live")
    page.wait_for_timeout(2500)  # at least one refresh
    assert [n for n in before if before[n] != every_table()[n]] == []


@pytest.mark.parametrize("path", ["/live", "/live/feed"])
@pytest.mark.parametrize("error,status,words", [
    (psycopg.OperationalError, 503, "Cannot read the database. Try again shortly."),
    (RuntimeError, 500, "That did not work. Try again shortly."),
])
def test_a_failed_read_is_a_page_with_the_banner_and_no_detail(page, monkeypatch, path, error,
                                                              status, words):
    seeded_url()

    def broken(*args):
        raise error("detail-that-must-not-show")

    client = in_process()
    monkeypatch.setattr(queries, "live_calls", broken)
    response = client.get(path)
    assert response.status_code == status
    assert_page(page, response.text, "Something went wrong", words)
    assert "detail-that-must-not-show" not in response.text and "Traceback" not in response.text


def test_the_home_page_and_the_bar_link_to_it(base, page):
    assert page.goto(base + "/").status == 200
    page.locator("main").get_by_role("link", name="Live view", exact=True).click()
    assert page.inner_text("h1") == "Live view" and page.url.endswith("/live")
    assert page.title() == "Live view · Companion calls"
    page.goto(base + "/")
    page.locator("main").get_by_role("link", name="Live view", exact=True).click()
    assert page.url.endswith("/live")


# ---------- it keeps itself up to date ----------

def test_a_new_event_shows_without_reloading_the_page(base, page, world):  # noqa: F811
    busy = world["fake"][0]
    assert page.goto(base + "/live").status == 200
    page.evaluate("window.__still_here = 1")
    before = page.get_by_test_id("live-event").count()
    new = envelope(busy, 200, "turn.final", "fake", turn_no=9, speaker="resident",
                   text="A brand new sentence arrived", started_ms=1, ended_ms=2, filler_count=1,
                   pause_count=0, long_pause_count=0)
    put_events(busy, [new])
    page.wait_for_function("t => document.querySelector('main').innerText.includes(t)",
                           arg="9. Test Resident Fake: A brand new sentence arrived", timeout=9000)
    assert page.evaluate("window.__still_here") == 1  # the same page, not a reload
    assert page.get_by_test_id("live-event").count() == before + 1
    url = seeded_url()
    assert lines(page.locator("main")) == expected_page(url, ["fake"])[0]
    # a call that starts after the page opened shows too, and one that ends leaves
    put_call("fake", "Test Resident Later", "in_progress", "20")
    change("update calls set status = 'completed' where id = %s", busy)
    page.wait_for_function("() => document.querySelector('main').innerText.includes('Test Resident Later')",
                           timeout=9000)
    page.wait_for_function("() => !document.querySelector('main').innerText.includes('A brand new')",
                           timeout=9000)
    assert page.evaluate("window.__still_here") == 1
    assert lines(page.locator("main")) == expected_page(url, ["fake"])[0]
    assert_banner(page, *BANNER["fake"])


def test_the_feed_is_the_page_body_without_the_bar(base, page, world):  # noqa: F811
    import urllib.request
    html = urllib.request.urlopen(base + "/live/feed", timeout=10).read().decode()
    assert "mode-banner" not in html and "<html" not in html
    page.set_content(f"<main>{html}</main>")
    whole, _ = expected_page(seeded_url(), ["fake"])
    assert lines(page.locator("main")) == whole[1:]  # all but the heading, which the page owns


# ---------- the real app, reading companion only ----------

@pytest.mark.parametrize("mode", ["sim", "live"])
def test_the_real_app_in_this_mode_reads_companion(page, monkeypatch, mode):
    url = contract.db_url("companion")
    monkeypatch.setenv("DATABASE_URL", url)
    address, env = serve(mode)
    try:
        before = run(url, "select count(*) as n from call_events")[0]["n"]
        assert page.goto(address + "/live").status == 200
        assert only(page, "db-name").inner_text() == "companion"
        cards = check_live(page, url, SOURCES[mode], *BANNER[mode])
        assert "fa4e" not in page.content()
        assert run(url, "select count(*) as n from call_events")[0]["n"] == before
        assert [c["id"] for c, _ in cards] == [c["id"] for c in expected_calls(url, SOURCES[mode])]
    finally:
        stop(env)
