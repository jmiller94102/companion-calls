"""C-dash: the /family staff surface journey J3 needs (unlocked; DECISIONS.md 2026-12-16).

The staff page shows why a held resident's update is held (family-reason, data-reason
urgent_alert or staff), offers a lift-hold form that records when a coordinator spoke with the
family (UTC), refuses a blank contact time (lift-refused), and lifts a hold only with a contact
time: family_update_status becomes normal, set_by staff. The mode survives a reload. Product
rules still hold: nothing is sent, the mode is the strictest of the stored status, the newest
note and the contract's rule, and the page keeps the mode banner.
"""
import datetime as dt

import pytest
from playwright.sync_api import sync_playwright

from db import contract
from tests.contract.seeded import fid, rows, seeded_url
from tests.dash.test_c2_pages import (RESIDENTS, add, base, browser, change, fresh,  # noqa: F401
                                      in_process, only, page, seen)

ALPHA, BRAVO, CHARLIE, DELTA = RESIDENTS
CONTACTED = "2026-12-16T10:00"  # what the lift form sends; read as UTC
UTC = dt.UTC


def app():
    seeded_url()
    return in_process()


def section(page, who):
    found = [e for e in seen(page, "resident") if e.get_attribute("data-id") == who]
    assert len(found) == 1, who
    return found[0]


def status(who):
    return rows("select * from family_update_status where resident_id = %s", who)[0]


def staff_hold(who):
    change("update family_update_status set mode = 'hold', set_by = 'staff', reason_code = 'staff', "
           "family_contacted_at = null where resident_id = %s", who)


def urgent_alert(who, when):
    add("alerts", id=fid("3b" + who[-2:] + "01"), resident_id=who, level="urgent", kind="crisis",
        source="live_check", status="open", data_source="fake", created_at=when)


def lift(who, body, origin="http://testserver", client=None):
    headers = {"Origin": origin} if origin else {}
    return (client or app()).post(f"/family/{who}/lift-hold", content=body,
                                  headers={"Content-Type": "application/x-www-form-urlencoded",
                                           **headers}, follow_redirects=False)


def shown(client, page, query=""):
    response = client.get("/family" + query)
    assert response.status_code == 200
    page.set_content(response.text)
    return response


# ---------- the reason ----------

def test_a_staff_hold_shows_its_reason_form_and_no_email(page, fresh):
    staff_hold(BRAVO)
    client = app()
    shown(client, page)
    bravo = section(page, BRAVO)
    assert bravo.get_attribute("data-mode") == "hold"
    reason = only(bravo, "family-reason")
    assert reason.get_attribute("data-reason") == "staff"
    assert "held by staff" in reason.inner_text().lower()
    assert len(seen(bravo, "held")) == 1 and not seen(bravo, "email")
    form = only(bravo, "lift-hold")
    assert form.get_attribute("method").lower() == "post"
    assert form.get_attribute("action") == f"/family/{BRAVO}/lift-hold"
    assert form.locator('input[name="family_contacted_at"]').count() == 1
    assert form.locator("button").count() == 1


def test_an_urgent_alert_in_the_last_7_days_holds_with_its_reason(page, fresh):
    urgent_alert(CHARLIE, dt.datetime.now(UTC) - dt.timedelta(hours=1))
    client = app()
    shown(client, page)
    charlie = section(page, CHARLIE)
    assert charlie.get_attribute("data-mode") == "hold"
    reason = only(charlie, "family-reason")
    assert reason.get_attribute("data-reason") == "urgent_alert"
    assert "urgent alert" in reason.inner_text().lower()
    assert len(seen(charlie, "held")) == 1 and not seen(charlie, "email")
    assert len(seen(charlie, "lift-hold")) == 1


def test_a_normal_or_quiet_resident_has_no_reason_and_no_lift_form(page, fresh):
    client = app()
    shown(client, page)
    for who, mode in ((ALPHA, "normal"), (BRAVO, "normal"), (CHARLIE, "quiet")):
        part = section(page, who)
        assert part.get_attribute("data-mode") == mode, who
        assert not seen(part, "family-reason") and not seen(part, "lift-hold"), who


def test_an_urgent_alert_older_than_7_days_is_not_the_reason(page, fresh):
    # Seeded Delta is held by system with an urgent alert from the seed week, more than 7 days
    # old: the contract names only an urgent alert in the last 7 days or a staff hold as reasons.
    urgent_alert(BRAVO, dt.datetime.now(UTC) - dt.timedelta(days=8))
    change("update family_update_status set mode = 'hold', set_by = 'system', "
           "reason_code = 'urgent_alert' where resident_id = %s", BRAVO)
    client = app()
    shown(client, page)
    for who in (BRAVO, DELTA):
        part = section(page, who)
        assert part.get_attribute("data-mode") == "hold", who
        assert len(seen(part, "held")) == 1 and not seen(part, "family-reason"), who
        assert not seen(part, "lift-hold"), who


def test_an_urgent_alert_holds_even_when_staff_set_quiet(page, fresh):
    change("update family_update_status set mode = 'quiet', set_by = 'staff', "
           "reason_code = 'clinician_flag' where resident_id = %s", BRAVO)
    urgent_alert(BRAVO, dt.datetime.now(UTC) - dt.timedelta(minutes=5))
    client = app()
    shown(client, page)
    bravo = section(page, BRAVO)
    assert bravo.get_attribute("data-mode") == "hold"
    assert only(bravo, "family-reason").get_attribute("data-reason") == "urgent_alert"


# ---------- the lift, refused ----------

@pytest.mark.parametrize("body", ["", "family_contacted_at=", "family_contacted_at=not-a-date",
                                  "family_contacted_at=%20%20"], ids=["no field", "blank",
                                                                     "not a date", "spaces"])
def test_a_lift_with_no_contact_time_is_refused_and_changes_nothing(page, fresh, body):
    staff_hold(BRAVO)
    before = status(BRAVO)
    client = app()
    response = lift(BRAVO, body, client=client)
    assert response.status_code == 303
    assert response.headers["location"] == f"/family?lift-refused={BRAVO}"
    shown(client, page, f"?lift-refused={BRAVO}")
    bravo = section(page, BRAVO)
    assert bravo.get_attribute("data-mode") == "hold"
    assert len(seen(bravo, "lift-refused")) == 1
    assert only(bravo, "family-reason").get_attribute("data-reason") == "staff"
    assert not seen(bravo, "email")
    after = status(BRAVO)
    assert after["mode"] == "hold" and after["set_by"] == "staff"
    assert after["family_contacted_at"] is None
    assert after["updated_at"] == before["updated_at"]
    # the refusal belongs to her section alone
    for who in (ALPHA, CHARLIE, DELTA):
        assert not seen(section(page, who), "lift-refused"), who


def test_a_refusal_without_the_parameter_shows_nothing(page, fresh):
    staff_hold(BRAVO)
    client = app()
    shown(client, page)
    assert not seen(page.locator("main"), "lift-refused")


# ---------- the lift, accepted ----------

def test_a_lift_with_a_contact_time_lifts_the_hold_and_records_it_in_utc(page, fresh):
    staff_hold(BRAVO)
    client = app()
    response = lift(BRAVO, f"family_contacted_at={CONTACTED}", client=client)
    assert response.status_code == 303 and response.headers["location"] == "/family"
    row = status(BRAVO)
    assert row["mode"] == "normal" and row["set_by"] == "staff"
    assert row["family_contacted_at"] is not None
    assert row["family_contacted_at"].astimezone(UTC) == dt.datetime(2026, 12, 16, 10, 0,
                                                                     tzinfo=UTC)
    assert row["reason_code"] is None
    shown(client, page)
    bravo = section(page, BRAVO)
    assert bravo.get_attribute("data-mode") == "normal"
    assert not seen(bravo, "family-reason") and not seen(bravo, "held")
    assert not seen(bravo, "lift-hold") and not seen(bravo, "lift-refused")
    assert len(seen(bravo, "email")) == 1
    # reload: still normal, still no reason
    shown(client, page)
    bravo = section(page, BRAVO)
    assert bravo.get_attribute("data-mode") == "normal"
    assert not seen(bravo, "family-reason")


def test_a_blank_form_uses_a_contact_time_already_on_the_row(page, fresh):
    staff_hold(BRAVO)
    change("update family_update_status set family_contacted_at = %s where resident_id = %s",
           dt.datetime(2026, 12, 15, 9, 30, tzinfo=UTC), BRAVO)
    client = app()
    response = lift(BRAVO, "family_contacted_at=", client=client)
    assert response.status_code == 303 and response.headers["location"] == "/family"
    row = status(BRAVO)
    assert row["mode"] == "normal" and row["set_by"] == "staff"
    assert row["family_contacted_at"].astimezone(UTC) == dt.datetime(2026, 12, 15, 9, 30,
                                                                     tzinfo=UTC)


def test_a_contact_time_with_an_offset_is_stored_in_utc(page, fresh):
    staff_hold(BRAVO)
    client = app()
    response = lift(BRAVO, "family_contacted_at=2026-12-16T12:00%2B02:00", client=client)
    assert response.status_code == 303
    row = status(BRAVO)
    assert row["family_contacted_at"].astimezone(UTC) == dt.datetime(2026, 12, 16, 10, 0,
                                                                     tzinfo=UTC)


def test_a_staff_hold_lifts_even_when_the_row_did_not_exist_yet(page, fresh):
    # Hold from an urgent alert with no status row: a recorded contact creates the row.
    change("delete from family_update_status where resident_id = %s", CHARLIE)
    urgent_alert(CHARLIE, dt.datetime.now(UTC) - dt.timedelta(hours=1))
    assert rows("select 1 from family_update_status where resident_id = %s", CHARLIE) == []
    client = app()
    response = lift(CHARLIE, f"family_contacted_at={CONTACTED}", client=client)
    assert response.status_code == 303 and response.headers["location"] == "/family"
    row = status(CHARLIE)
    assert row["mode"] == "normal" and row["set_by"] == "staff"
    assert row["family_contacted_at"].astimezone(UTC) == dt.datetime(2026, 12, 16, 10, 0,
                                                                     tzinfo=UTC)


# ---------- guards on the route ----------

def test_a_lift_from_another_origin_is_refused(page, fresh):
    staff_hold(BRAVO)
    before = status(BRAVO)
    client = app()
    response = lift(BRAVO, f"family_contacted_at={CONTACTED}", origin="http://evil.example",
                    client=client)
    assert response.status_code == 403
    after = status(BRAVO)
    assert after["mode"] == "hold" and after["family_contacted_at"] is None
    assert after["updated_at"] == before["updated_at"]


def test_a_lift_for_an_unknown_resident_is_not_found(page, fresh):
    client = app()
    response = lift(fid("dead"), f"family_contacted_at={CONTACTED}", client=client)
    assert response.status_code == 404


def test_a_lift_cannot_touch_a_resident_outside_this_modes_sources(page, fresh):
    staff_hold(BRAVO)
    change("update residents set data_source = 'sim' where id = %s", BRAVO)
    client = app()
    response = lift(BRAVO, f"family_contacted_at={CONTACTED}", client=client)
    assert response.status_code == 404
    row = status(BRAVO)
    assert row["mode"] == "hold" and row["family_contacted_at"] is None


def test_looking_at_the_page_writes_nothing(page, fresh):
    before = rows("select * from family_update_status order by resident_id")
    client = app()
    for _ in range(2):
        shown(client, page)
    after = rows("select * from family_update_status order by resident_id")
    assert after == before


# ---------- the preview's strictest rule and sending ----------

def test_a_lifted_hold_with_a_skipped_hold_note_still_previews_hold_and_sends_nothing(page, fresh):
    staff_hold(BRAVO)
    week = dt.date(2026, 12, 7)
    add("family_updates", resident_id=BRAVO, week_of=week, mode="hold", status="skipped_hold",
        data_source="fake")
    client = app()
    response = lift(BRAVO, f"family_contacted_at={CONTACTED}", client=client)
    assert response.status_code == 303
    row = status(BRAVO)
    assert row["mode"] == "normal" and row["set_by"] == "staff"
    shown(client, page)
    bravo = section(page, BRAVO)
    # the newest note's hold mode is the stricter rule, as C4 locks
    assert bravo.get_attribute("data-mode") == "hold"
    assert len(seen(bravo, "held")) == 1 and not seen(bravo, "email")
    note = rows("select * from family_updates where resident_id = %s and week_of = %s",
                BRAVO, week)[0]
    assert note["status"] == "skipped_hold" and note["sent_at"] is None


def test_the_staff_page_keeps_the_mode_banner(page, fresh):
    staff_hold(BRAVO)
    client = app()
    shown(client, page)
    assert only(page, "mode-banner").inner_text() == "FAKE DATA"


# ---------- a person in the browser, as J3 drives it ----------

def test_in_the_browser_the_hold_lifts_only_with_a_time_and_survives_reload(base, page, fresh):
    staff_hold(BRAVO)
    page.goto(base + "/family")
    part = page.locator(f'[data-testid="resident"][data-id="{BRAVO}"]')
    assert part.get_attribute("data-mode") == "hold"
    assert part.locator('[data-testid="family-reason"]').get_attribute("data-reason") == "staff"
    form = part.locator('form[data-testid="lift-hold"]')
    with page.expect_navigation():
        form.locator("button").click()
    part = page.locator(f'[data-testid="resident"][data-id="{BRAVO}"]')
    assert part.locator('[data-testid="lift-refused"]').count() == 1
    assert part.get_attribute("data-mode") == "hold"
    assert status(BRAVO)["family_contacted_at"] is None
    part.locator('input[name="family_contacted_at"]').fill(CONTACTED)
    with page.expect_navigation():
        part.locator('form[data-testid="lift-hold"] button').click()
    part = page.locator(f'[data-testid="resident"][data-id="{BRAVO}"]')
    assert part.get_attribute("data-mode") == "normal"
    assert part.locator('[data-testid="family-reason"]').count() == 0
    assert part.locator('[data-testid="held"]').count() == 0
    row = status(BRAVO)
    assert row["mode"] == "normal" and row["set_by"] == "staff"
    assert row["family_contacted_at"].astimezone(UTC) == dt.datetime(2026, 12, 16, 10, 0,
                                                                     tzinfo=UTC)
    page.reload()
    part = page.locator(f'[data-testid="resident"][data-id="{BRAVO}"]')
    assert part.get_attribute("data-mode") == "normal"
    assert part.locator('[data-testid="family-reason"]').count() == 0
    assert part.locator('[data-testid="held"]').count() == 0
