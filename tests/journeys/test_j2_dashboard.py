"""Journey J2: the dashboard. A person opens the needs-a-person and residents pages and sees
exactly the planted cases; a community with nothing to show says so; with the database down the
page shows an error banner and no stack trace; an acknowledged alert stays acknowledged after
a reload.

Runs against the app started from HEAD (make verify-journeys), in fake mode. Each path starts
from the seeded fake week and reseeds it afterwards, so the next journey finds the planted cases."""
import os

import psycopg
import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

from dashboard.app import create_app
from db import contract
from tests.contract.seeded import PLANTED, fid, seed_cli

BASE = f"http://127.0.0.1:{os.environ.get('PORT', '8000')}"
RESIDENTS = [fid(f"a00{i}") for i in range(1, 5)]
EMPTY_NEEDS = "Nothing needs a person right now."
EMPTY_RESIDENTS = "No residents yet."
ERROR = "Cannot read the database. Try again shortly."
LEAK = "connection refused: detail-that-must-not-show"


def reseed():
    r = seed_cli("--reset")
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.fixture
def seeded():
    reseed()
    yield
    reseed()


@pytest.fixture
def page():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser.new_page()
        browser.close()


def shown(page, testid):
    return [e.get_attribute("data-id") for e in page.locator(f'[data-testid="{testid}"]').all()]


def card(page, testid, ident):
    return page.locator(f'[data-testid="{testid}"][data-id="{ident}"]')


def only(page, testid):
    found = page.locator(f'[data-testid="{testid}"]').all()
    assert len(found) == 1, (testid, len(found))
    return found[0]


def test_success(seeded, page, evidence):
    response = page.goto(BASE + "/needs-a-person")
    evidence.record("the needs-a-person page answers 200", response.status == 200)
    alerts, flags = shown(page, "alert"), shown(page, "clinician-flag")
    evidence.record("the planted alerts show, exactly and nothing else",
                    sorted(alerts) == sorted(PLANTED["needs_a_person"]["alerts"]))
    evidence.record("the planted clinician flags show, exactly and nothing else",
                    flags == PLANTED["needs_a_person"]["clinician_flags"])
    html = page.content()
    evidence.record("no closed alert shows", not [i for i in PLANTED["closed_alerts"] if i in html])
    evidence.record("the empty message does not show", page.locator('[data-testid="empty"]').count() == 0)
    levels = [e.get_attribute("data-level") for e in page.locator('[data-testid="alert"]').all()]
    evidence.record("the urgent alert comes before the same-day one", levels == ["urgent", "same_day"])
    flag = card(page, "clinician-flag", PLANTED["needs_a_person"]["clinician_flags"][0]).inner_text().lower()
    evidence.record("the flag says changes in conversation and not a diagnosis",
                    "changes in conversation" in flag and "not a diagnosis" in flag)
    evidence.screenshot(page, "needs-a-person")

    page.get_by_role("link", name="Residents", exact=True).click()
    page.wait_for_url("**/residents")
    found = shown(page, "resident")
    evidence.record("the residents page lists the seeded residents, exactly and nothing else",
                    found == RESIDENTS)
    modes = {who: only(card(page, "resident", who), "family-mode").inner_text() for who in found}
    evidence.record("each resident shows her planted family mode", modes == PLANTED["family_modes"])
    updates = {}
    for who in found:
        u = only(card(page, "resident", who), "family-update")
        updates[who] = [u.get_attribute("data-mode"), u.get_attribute("data-status")]
    evidence.record("each resident shows her newest planted family update",
                    updates == PLANTED["family_updates"])
    missed = sorted(e.get_attribute("data-id") for e in page.locator('[data-testid="call"]').all()
                    if e.get_attribute("data-status") == "missed")
    evidence.record("the planted missed calls show and no other call is missed",
                    missed == sorted(PLANTED["missed_calls"]))
    with contract.connect() as c:
        want = sorted(str(r["id"]) for r in c.execute(
            "select id from calls where data_source = any(%s)",
            [contract.readable_sources()]).fetchall())
    evidence.record("the residents page lists exactly the calls in the database, none else",
                    sorted(shown(page, "call")) == want)
    evidence.screenshot(page, "residents")

    page.goto(BASE + "/needs-a-person")
    card(page, "alert", fid("e003")).get_by_role("link", name="open the call").click()
    page.wait_for_url(f"**/calls/{fid('c405')}")
    evidence.record("an alert's call link opens that call's page",
                    "Call detail" in page.title() and "Charlie," in page.inner_text("main"))
    evidence.save(13)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])


def test_empty(seeded, page, evidence):
    with contract.connect() as c:
        c.execute("truncate residents cascade")  # a community with no one and no calls
    page.goto(BASE + "/needs-a-person")
    evidence.record("needs-a-person says nothing needs a person",
                    only(page, "empty").inner_text() == EMPTY_NEEDS)
    evidence.record("no alert is listed", page.locator('[data-testid="alert"]').count() == 0)
    evidence.record("no clinician flag is listed",
                    page.locator('[data-testid="clinician-flag"]').count() == 0)
    page.goto(BASE + "/residents")
    evidence.record("residents says there are no residents",
                    only(page, "empty").inner_text() == EMPTY_RESIDENTS)
    evidence.record("no resident is listed", page.locator('[data-testid="resident"]').count() == 0)
    evidence.save(5)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])


def test_error(page, evidence, monkeypatch):
    app = create_app()  # the real app, started while the database is still up
    client = TestClient(app, raise_server_exceptions=False)

    def down(*args, **kwargs):
        raise psycopg.OperationalError(LEAK)

    monkeypatch.setattr(contract, "connect", down)
    for path in ["/needs-a-person", "/residents"]:
        response = client.get(path)
        evidence.record(f"{path} answers 503 with the database down", response.status_code == 503)
        page.set_content(response.text)
        evidence.record(f"{path} shows the error banner",
                        only(page, "error-banner").inner_text() == ERROR)
        evidence.record(f"{path} still shows the mode banner",
                        only(page, "mode-banner").inner_text() == "FAKE DATA")
        leaked = [w for w in ["Traceback", "OperationalError", "psycopg", LEAK, "Nothing needs",
                              "No residents"] if w in response.text]
        evidence.record(f"{path} shows no stack trace and no database detail", not leaked)
    evidence.save(8)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])


def test_reload(seeded, page, evidence):
    page.goto(BASE + "/needs-a-person")
    alert = card(page, "alert", fid("e002"))
    evidence.record("the open alert is listed before acknowledging",
                    alert.count() == 1 and alert.get_attribute("data-status") == "open")
    evidence.record("the open alert offers Acknowledge", alert.get_by_test_id("acknowledge").count() == 1)
    with page.expect_navigation():
        alert.get_by_test_id("acknowledge").click()
    alert = card(page, "alert", fid("e002"))
    evidence.record("after acknowledging it shows acknowledged",
                    alert.count() == 1 and alert.get_attribute("data-status") == "acknowledged")
    evidence.record("the acknowledged alert offers no Acknowledge button",
                    alert.get_by_test_id("acknowledge").count() == 0)
    with contract.connect() as c:
        row = c.execute("select status, acknowledged_by, acknowledged_at from alerts where id = %s",
                        [fid("e002")]).fetchone()
    evidence.record("the database saved the status", str(row["status"]) == "acknowledged")
    evidence.record("the database recorded who acknowledged it", row["acknowledged_by"] == "dashboard")
    evidence.record("the database recorded when it was acknowledged", row["acknowledged_at"] is not None)

    page.reload()
    alert = card(page, "alert", fid("e002"))
    evidence.record("after a reload the alert is still acknowledged",
                    alert.count() == 1 and alert.get_attribute("data-status") == "acknowledged")
    evidence.record("after a reload there is still no Acknowledge button",
                    alert.get_by_test_id("acknowledge").count() == 0)
    evidence.record("the acknowledged alert is still listed",
                    sorted(shown(page, "alert")) == sorted(PLANTED["needs_a_person"]["alerts"]))
    evidence.screenshot(page, "acknowledged-after-reload")
    evidence.save(10)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])
