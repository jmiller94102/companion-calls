"""Journey J6: the live view. A person opens it from the home page and sees a call that is
happening now with the words said so far; it keeps itself up to date.

Runs against the app started from HEAD (make verify-journeys), in fake mode. It plants one
in-progress fake call and its events in the database that app reads, and removes them after."""
import os

import pytest
from playwright.sync_api import sync_playwright
from psycopg.types.json import Jsonb

from db import contract
from tests.contract.seeded import fid

BASE = f"http://127.0.0.1:{os.environ.get('PORT', '8000')}"
CALL, RESIDENT = fid("6a01"), fid("6a02")
NAME = "Journey Six"
HERS = "I went to the garden today"
HIS = "How is the garden this week?"
LATER = "The roses are out now"
EMPTY = "No call is happening now."


def event(seq, type_, **payload):
    return {"v": 1, "type": type_, "call_id": CALL, "seq": seq, "at": "2026-12-15T17:00:00.000Z",
            "data_source": "fake", "payload": payload}


def turn(seq, turn_no, speaker, text):
    return event(seq, "turn.final", turn_no=turn_no, speaker=speaker, text=text, started_ms=turn_no * 1000,
                 ended_ms=turn_no * 1000 + 900, filler_count=0, pause_count=0, long_pause_count=0)


def add_events(*events):
    with contract.connect() as c:
        for e in events:
            c.execute("insert into call_events (call_id, at, type, payload) values (%s, %s, %s, %s)",
                      [CALL, e["at"], e["type"], Jsonb(e)])


def clean():
    with contract.connect() as c:
        c.execute("delete from calls where id = %s", [CALL])  # its events go with it
        c.execute("delete from residents where id = %s", [RESIDENT])


@pytest.fixture
def planted():
    clean()
    with contract.connect() as c:
        c.execute("insert into residents (id, first_name, last_name, timezone, data_source) "
                  "values (%s, 'Journey', 'Six', 'America/Los_Angeles', 'fake')", [RESIDENT])
        c.execute("insert into calls (id, resident_id, data_source, scheduled_at, started_at, status) "
                  "values (%s, %s, 'fake', now(), now(), 'in_progress')", [CALL, RESIDENT])
    add_events(event(1, "call.started", resident_id=RESIDENT, mission_id=None),
               turn(2, 1, "resident", HERS), turn(3, 2, "companion", HIS))
    yield
    clean()


@pytest.fixture
def page():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser.new_page()
        browser.close()


def our_call(page):
    return page.locator(f'[data-testid="live-call"][data-id="{CALL}"]')


def test_success(planted, page, evidence):
    page.goto(BASE + "/")
    evidence.record("the home page links to the live view", page.get_by_role("link", name="Live view").count() == 1)
    page.get_by_role("link", name="Live view").click()
    page.wait_for_url("**/live")
    section = our_call(page)
    evidence.record("the planted call is listed once", section.count() == 1)
    evidence.record("it is named", NAME in section.inner_text())
    evidence.record("her words are shown", HERS in section.inner_text())
    evidence.record("the companion's words are shown", HIS in section.inner_text())
    evidence.record("the page counts one call", page.locator('[data-testid="live-count"]').inner_text()
                    .startswith("1 call happening"))
    evidence.screenshot(page, "live")
    section.get_by_role("link", name="open the call").click()
    page.wait_for_url(f"**/calls/{CALL}")
    evidence.record("the call link opens that call's page", "Call detail" in page.title() and "Journey," in page.inner_text("main"))
    evidence.save(7)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])


def test_empty(page, evidence):
    clean()
    page.goto(BASE + "/live")
    evidence.record("the page says no call is happening", page.locator('[data-testid="empty"]').inner_text() == EMPTY)
    evidence.record("no call is listed", page.locator('[data-testid="live-call"]').count() == 0)
    evidence.record("no count is shown", page.locator('[data-testid="live-count"]').count() == 0)
    evidence.save(3)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])


def test_reload(planted, page, evidence):
    page.goto(BASE + "/live")
    evidence.record("the call is listed before the reload", our_call(page).count() == 1)
    page.reload()
    section = our_call(page)
    evidence.record("the call is listed after the reload", section.count() == 1)
    evidence.record("her words are still shown", HERS in section.inner_text())
    evidence.record("the companion's words are still shown", HIS in section.inner_text())
    evidence.save(4)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])


def test_update(planted, page, evidence):
    page.goto(BASE + "/live")
    page.evaluate("window.sameDocument = true")
    evidence.record("the new words are not there yet", LATER not in our_call(page).inner_text())
    add_events(turn(4, 3, "resident", LATER))
    page.wait_for_function(
        "([id, text]) => { const s = document.querySelector(`[data-testid=live-call][data-id='${id}']`);"
        " return s && s.innerText.includes(text); }", arg=[CALL, LATER], timeout=10000)  # the page polls every 2 s
    evidence.record("a new event shows without a reload", LATER in our_call(page).inner_text())
    evidence.record("the earlier words stay", HERS in our_call(page).inner_text())
    evidence.record("the page was not reloaded", page.evaluate("window.sameDocument === true"))
    evidence.save(4)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])
