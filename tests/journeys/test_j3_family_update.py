"""Journey J3: the family update. The weekly job drafts a note for a normal week and holds one
when there is a reason; a coordinator sees on the staff page why an update is held and can lift
a hold only once they have recorded speaking with the family.

Runs against the app started from HEAD (make verify-journeys), in fake mode. It plants one
fake resident with her family-update consent, a recipient and two completed calls with her own
lines in the last full week, runs the note job for her alone in process against the same fake
database the app reads, and removes every row it planted afterwards."""
import datetime as dt
import os

import pytest
from playwright.sync_api import sync_playwright

from dashboard import family_note
from db import contract
from tests.contract.seeded import fid

BASE = f"http://127.0.0.1:{os.environ.get('PORT', '8000')}"
RID = fid("3a01")
CALL1, CALL2 = fid("3a11"), fid("3a12")
RECIPIENT, ALERT = fid("3a13"), fid("3a14")
UTC = dt.UTC
LINE1 = "I love sitting on the porch and watching the birds"
LINE2 = "I picked tomatoes from the garden and shared them with June"
CONTACTED = "2026-12-16T10:00"  # what the lift form sends; read as UTC
TODAY = dt.datetime.now(UTC).date()
MONDAY = TODAY - dt.timedelta(days=TODAY.weekday()) - dt.timedelta(days=7)  # last full week


def at(day, hour=18):
    return dt.datetime.combine(day, dt.time(hour), tzinfo=UTC)


def clean():
    with contract.connect() as c:
        for table in ("family_updates", "family_update_status", "alerts", "calls", "consents",
                      "family_prefs", "family_recipients"):
            c.execute(f"delete from {table} where resident_id = %s", [RID])
        c.execute("delete from residents where id = %s", [RID])


def plant():
    clean()
    with contract.connect() as c:
        c.execute("insert into residents (id, first_name, last_name, timezone, data_source) "
                  "values (%s, 'Journey', 'Three', 'America/Los_Angeles', 'fake')", [RID])
        c.execute("insert into consents (resident_id, kind, consented, share_with, "
                  "consent_text_version, consented_at) "
                  "values (%s, 'family_update', true, 'family', 'v1', now())", [RID])
        c.execute("insert into family_prefs (resident_id, family_name) values (%s, 'Mom')", [RID])
        c.execute("insert into family_recipients (id, resident_id, name, relationship, email, "
                  "active) values (%s, %s, 'Daughter Test', 'daughter', 'daughter@example.com', "
                  "true)", [RECIPIENT, RID])
        for call, day, line in ((CALL1, MONDAY, LINE1),
                                (CALL2, MONDAY + dt.timedelta(days=1), LINE2)):
            c.execute("insert into calls (id, resident_id, data_source, scheduled_at, started_at, "
                      "ended_at, status, end_reason) values (%s, %s, 'fake', %s, %s, %s, "
                      "'completed', 'goodbye')",
                      [call, RID, at(day), at(day), at(day) + dt.timedelta(minutes=6)])
            c.execute("insert into turns (call_id, turn_no, speaker, text, started_ms, ended_ms) "
                      "values (%s, 1, 'resident', %s, 1000, 4000)", [call, line])


def hold_staff():
    with contract.connect() as c:
        c.execute("insert into family_update_status (resident_id, mode, set_by, reason_code) "
                  "values (%s, 'hold', 'staff', 'staff')", [RID])


def urgent_alert(now):
    with contract.connect() as c:
        c.execute("insert into alerts (id, resident_id, level, kind, source, status, data_source, "
                  "created_at) values (%s, %s, 'urgent', 'crisis', 'live_check', 'open', 'fake', %s)",
                  [ALERT, RID, now - dt.timedelta(hours=1)])


def draft_week():
    now = dt.datetime.now(UTC)
    with contract.connect() as c:
        return family_note.run_week(c, MONDAY, now, sources=["fake"], resident_id=RID,
                                    write=True)[0]


def note_row():
    with contract.connect() as c:
        return c.execute("select * from family_updates where resident_id = %s and week_of = %s",
                         [RID, MONDAY]).fetchone()


def status_row():
    with contract.connect() as c:
        return c.execute("select * from family_update_status where resident_id = %s",
                         [RID]).fetchone()


def all_text(value):
    if isinstance(value, list):
        return " ".join(all_text(x) for x in value)
    return value if isinstance(value, str) else ""


def our_section(page):
    return page.locator(f'[data-testid="resident"][data-id="{RID}"]')


@pytest.fixture
def world():
    plant()
    yield
    clean()


@pytest.fixture
def page():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser.new_page()
        browser.close()


def test_success(world, page, evidence):
    found = draft_week()
    evidence.record("the job drafts a note for a normal week", found["outcome"] == "drafted")
    row = note_row()
    evidence.record("it is stored as a draft in normal mode",
                    row is not None and row["status"] == "draft" and row["mode"] == "normal")
    evidence.record("nothing is marked sent", row["sent_at"] is None)
    evidence.record("it quotes her own words", LINE1 in row["body_md"] and LINE2 in row["body_md"])
    hits = [h for t in (row["subject"], row["body_md"], all_text(row["sections"]))
            for h in family_note.banned_hits(t)]
    evidence.record("the note holds 0 words from the locked banned list", hits == [])
    evidence.record("the note counts her calls in the week",
                    row["sections"]["days_line"] == "We spoke on 2 of 2 days this week.")
    page.goto(BASE + "/family")
    section = our_section(page)
    evidence.record("the staff page shows her in normal mode",
                    section.count() == 1 and section.get_attribute("data-mode") == "normal")
    email = section.locator('[data-testid="email"]')
    evidence.record("the staff page previews her email with her moment",
                    email.count() == 1 and LINE1 in email.inner_text())
    evidence.record("the previewed email holds 0 banned words",
                    family_note.banned_hits(
                        email.inner_text().replace("not medical information", "")) == [])
    evidence.record("the staff page still shows the mode banner",
                    page.locator('[data-testid="mode-banner"]').inner_text() == "FAKE DATA")
    evidence.screenshot(page, "family-success")
    evidence.save(10)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])


def test_hold(world, page, evidence):
    urgent_alert(dt.datetime.now(UTC))
    found = draft_week()
    evidence.record("the job holds the week", found["outcome"] == "held")
    row = note_row()
    evidence.record("the stored row is skipped_hold in hold mode",
                    row is not None and row["status"] == "skipped_hold" and row["mode"] == "hold")
    evidence.record("no note was written or sent",
                    row["subject"] is None and row["body_md"] is None
                    and row["sections"] is None and row["sent_at"] is None)
    page.goto(BASE + "/family")
    section = our_section(page)
    evidence.record("the staff page shows her on hold", section.get_attribute("data-mode") == "hold")
    evidence.record("the staff page says the note was skipped",
                    f"Note for the week of {MONDAY}: skipped hold."
                    in section.locator('[data-testid="note-week"]').inner_text())
    reason = section.locator('[data-testid="family-reason"]')
    evidence.record("the staff page gives the reason as the urgent alert",
                    reason.count() == 1 and reason.get_attribute("data-reason") == "urgent_alert"
                    and "urgent alert" in reason.inner_text().lower())
    evidence.record("the staff page shows the held notice and no email",
                    section.locator('[data-testid="held"]').count() == 1
                    and section.locator('[data-testid="email"]').count() == 0)
    evidence.record("the staff page still shows the mode banner",
                    page.locator('[data-testid="mode-banner"]').inner_text() == "FAKE DATA")
    evidence.screenshot(page, "family-hold")
    evidence.save(8)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])


def test_cancel(world, page, evidence):
    hold_staff()
    page.goto(BASE + "/family")
    section = our_section(page)
    evidence.record("a staff hold is shown on the staff page",
                    section.get_attribute("data-mode") == "hold")
    reason = section.locator('[data-testid="family-reason"]')
    evidence.record("the staff page gives the reason as the staff hold",
                    reason.count() == 1 and reason.get_attribute("data-reason") == "staff"
                    and "held by staff" in reason.inner_text().lower())
    form = section.locator('form[data-testid="lift-hold"]')
    evidence.record("the held section offers a form to lift the hold",
                    form.count() == 1
                    and form.locator('input[name="family_contacted_at"]').count() == 1)
    with page.expect_navigation():
        form.locator("button").click()
    section = our_section(page)
    evidence.record("a lift with no family contact is refused on the page",
                    section.locator('[data-testid="lift-refused"]').count() == 1
                    and section.get_attribute("data-mode") == "hold")
    row = status_row()
    evidence.record("the refused lift leaves the hold and no contact time in the database",
                    row["mode"] == "hold" and row["family_contacted_at"] is None)
    page.goto(BASE + "/family")
    section = our_section(page)
    form = section.locator('form[data-testid="lift-hold"]')
    form.locator('input[name="family_contacted_at"]').fill(CONTACTED)
    with page.expect_navigation():
        form.locator("button").click()
    section = our_section(page)
    evidence.record("with the contact time the hold lifts on the page",
                    section.get_attribute("data-mode") == "normal"
                    and section.locator('[data-testid="family-reason"]').count() == 0
                    and section.locator('[data-testid="held"]').count() == 0)
    row = status_row()
    evidence.record("the database records when staff spoke with the family, in UTC",
                    row["family_contacted_at"] is not None
                    and row["family_contacted_at"].strftime("%Y-%m-%d %H:%M") == "2026-12-16 10:00")
    evidence.record("the lifted row is normal, set by staff",
                    row["mode"] == "normal" and row["set_by"] == "staff")
    evidence.screenshot(page, "family-lift")
    evidence.save(8)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])


def test_reload(world, page, evidence):
    hold_staff()
    page.goto(BASE + "/family")
    section = our_section(page)
    evidence.record("the hold is shown before the reload",
                    section.get_attribute("data-mode") == "hold"
                    and section.locator('[data-testid="family-reason"]').count() == 1)
    page.reload()
    section = our_section(page)
    evidence.record("the hold is still shown after the reload",
                    section.get_attribute("data-mode") == "hold")
    reason = section.locator('[data-testid="family-reason"]')
    evidence.record("the reason is still shown after the reload",
                    reason.count() == 1 and reason.get_attribute("data-reason") == "staff")
    evidence.record("the held notice is still shown after the reload",
                    section.locator('[data-testid="held"]').count() == 1)
    row = status_row()
    evidence.record("the stored mode is unchanged in the database",
                    row["mode"] == "hold" and row["set_by"] == "staff")
    evidence.save(5)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])
