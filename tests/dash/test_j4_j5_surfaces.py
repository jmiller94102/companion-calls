"""C-dash: the dashboard surfaces journeys J4 and J5 need (unlocked; DECISIONS.md 2026-12-16
"C-dash: dashboard surfaces J4 and J5 need").

J4: /needs-a-person shows each new clinician flag as a card that says changes in conversation,
not a diagnosis, with moved metrics (baseline and now), her quotes with turn N, and a Dismiss
button posting to /flags/{id}/dismiss. Dismiss sets status dismissed, reviewed_by dashboard and
reviewed_at, keeps the row, and moves family_update_status to the contract rule's mode with
set_by system and reason_code null. family_note.run_week(write=True) upserts family_update_status
for each resident it processes: mode from contract.family_update_mode, reason_code clinician_flag
/ urgent_alert / same_day_alert / trend / null; staff-set rows are left alone; write=False
writes nothing.
J5: an acknowledged alert shows form[data-testid="close-alert"] posting close_reason to
/alerts/{id}/close; the select offers exactly contract.CloseReason; another origin is 403; a
missing or unknown reason is 400 and changes nothing; success closes it as a person (status,
close_reason, closed_by dashboard, closed_at, acknowledge columns kept), 303 to /needs-a-person,
and it leaves the list. Open alerts keep Acknowledge and no close form.
"""
import datetime as dt
import uuid

import pytest

from dashboard import actions, family_note
from db import contract
from tests.contract.seeded import fid, rows, seeded_url
from tests.dash.test_c2_pages import (RESIDENTS, add, base, browser, change, fresh,  # noqa: F401
                                      in_process, only, page, seen)

ALPHA, BRAVO, CHARLIE, DELTA = RESIDENTS
FLAG = fid("f001")
URGENT_ACK = fid("e003")
OPEN_SAME_DAY = fid("e002")
CLOSED_ALERT = fid("e001")
UTC = dt.UTC
ORIGIN = "http://testserver"


def app():
    seeded_url()
    return in_process()


def section(page, testid, ident):
    found = [e for e in seen(page, testid) if e.get_attribute("data-id") == ident]
    assert len(found) == 1, (testid, ident)
    return found[0]


def needs(client, page):
    response = client.get("/needs-a-person")
    assert response.status_code == 200
    page.set_content(response.text)
    return response


def post(client, path, body="", origin=ORIGIN):
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    if origin:
        headers["Origin"] = origin
    return client.post(path, content=body, headers=headers, follow_redirects=False)


def flag_row(flag_id):
    found = rows("select * from clinician_flags where id = %s", flag_id)
    return found[0] if found else None


def alert_row(alert_id):
    return rows("select * from alerts where id = %s", alert_id)[0]


def status_row(who):
    found = rows("select * from family_update_status where resident_id = %s", who)
    return found[0] if found else None


def plant_flag(flag_id, who, summary="A planted change."):
    add("clinician_flags", id=flag_id, resident_id=who, weeks_sustained=2,
        metrics={"long_pause_count": {"baseline": 2.0, "now": 8.0}},
        excerpts=[{"call_id": fid("c304"), "turn_no": 7,
                   "quote": "the thing, where you get the stamps"}],
        summary=summary, status=contract.FlagStatus.NEW, data_source="fake")


def plant_alert(alert_id, who, level, created_at=None):
    add("alerts", id=alert_id, resident_id=who, level=level, kind="crisis", source="live_check",
        status="open", data_source="fake", created_at=created_at or dt.datetime.now(UTC))


# ---------- J4: the flag card and Dismiss ----------

def test_a_new_flag_card_shows_its_words_and_a_dismiss_form(page, fresh):
    client = app()
    needs(client, page)
    card = section(page, "clinician-flag", FLAG)
    text = card.inner_text().lower()
    assert "changes in conversation" in text and "not a diagnosis" in text
    assert "long pause count" in text and "baseline" in text and "now" in text
    assert "turn 7" in text
    form = only(card, "dismiss").locator("xpath=ancestor::form")
    assert form.get_attribute("method").lower() == "post"
    assert form.get_attribute("action") == f"/flags/{FLAG}/dismiss"


def test_a_flag_without_her_clinician_consent_shows_no_card(page, fresh):
    change("update consents set consented = false where resident_id = %s "
           "and kind = 'speech_analysis'", CHARLIE)
    client = app()
    needs(client, page)
    assert not seen(page.locator("main"), "clinician-flag")
    assert not seen(page.locator("main"), "dismiss")


def test_dismissing_a_flag_marks_it_dismissed_and_keeps_the_row(page, fresh):
    before = flag_row(FLAG)
    client = app()
    response = post(client, f"/flags/{FLAG}/dismiss")
    assert response.status_code == 303
    assert response.headers["location"] == "/needs-a-person"
    after = flag_row(FLAG)
    assert after["status"] == contract.FlagStatus.DISMISSED
    assert after["reviewed_by"] == "dashboard" and after["reviewed_at"] is not None
    for key in ("metrics", "excerpts", "weeks_sustained", "summary", "resident_id"):
        assert after[key] == before[key], key
    needs(client, page)
    assert not [e for e in seen(page, "clinician-flag")
                if e.get_attribute("data-id") == FLAG]
    assert not seen(page.locator("main"), "dismiss")


def test_dismiss_moves_the_family_status_to_the_contract_rule(page, fresh):
    # Charlie's seeded same_day alert is still open, so the rule gives quiet, not normal.
    client = app()
    post(client, f"/flags/{FLAG}/dismiss")
    with contract.connect(seeded_url()) as c:
        rule = contract.family_update_mode(c, CHARLIE)
    row = status_row(CHARLIE)
    assert row["mode"] == rule and row["mode"] == contract.UpdateMode.QUIET
    assert row["set_by"] == contract.SetBy.SYSTEM and row["reason_code"] is None


def test_dismiss_with_nothing_else_gives_normal_mode_and_no_reason(page, fresh):
    change("delete from alerts where resident_id = %s", CHARLIE)
    client = app()
    post(client, f"/flags/{FLAG}/dismiss")
    row = status_row(CHARLIE)
    assert row["mode"] == contract.UpdateMode.NORMAL
    assert row["set_by"] == contract.SetBy.SYSTEM and row["reason_code"] is None
    with contract.connect(seeded_url()) as c:
        assert contract.family_update_mode(c, CHARLIE) == contract.UpdateMode.NORMAL


def test_dismissing_one_flag_leaves_every_other_flag_and_status_alone(page, fresh):
    other = fid("f002")
    plant_flag(other, CHARLIE, "A second planted change.")
    before_other = flag_row(other)
    before_bravo, before_delta = status_row(BRAVO), status_row(DELTA)
    client = app()
    post(client, f"/flags/{FLAG}/dismiss")
    assert flag_row(FLAG)["status"] == contract.FlagStatus.DISMISSED
    assert flag_row(other) == before_other
    assert status_row(BRAVO) == before_bravo and status_row(DELTA) == before_delta
    needs(client, page)
    assert [e.get_attribute("data-id") for e in seen(page, "clinician-flag")] == [other]


def test_a_dismiss_from_another_origin_is_refused(page, fresh):
    before = flag_row(FLAG)
    client = app()
    response = post(client, f"/flags/{FLAG}/dismiss", origin="http://evil.example")
    assert response.status_code == 403
    assert flag_row(FLAG) == before


def test_a_dismiss_of_an_unknown_or_other_source_flag_is_not_found(page, fresh):
    client = app()
    assert post(client, f"/flags/{uuid.uuid4()}/dismiss").status_code == 404
    change("update clinician_flags set data_source = 'sim' where id = %s", FLAG)
    before = flag_row(FLAG)
    assert post(client, f"/flags/{FLAG}/dismiss").status_code == 404
    assert flag_row(FLAG) == before


def test_a_second_dismiss_changes_nothing(page, fresh):
    client = app()
    post(client, f"/flags/{FLAG}/dismiss")
    first = flag_row(FLAG)
    assert post(client, f"/flags/{FLAG}/dismiss").status_code == 303
    assert flag_row(FLAG) == first


def test_a_staff_set_status_row_is_left_alone_by_dismiss(page, fresh):
    change("update family_update_status set mode = 'hold', set_by = 'staff', "
           "reason_code = 'staff' where resident_id = %s", CHARLIE)
    before = status_row(CHARLIE)
    client = app()
    post(client, f"/flags/{FLAG}/dismiss")
    assert status_row(CHARLIE) == before


# ---------- J4: run_week writes family_update_status from the contract rule ----------

MONDAY = dt.date(2026, 12, 14)
NOW = dt.datetime(2026, 12, 16, 9, 0, tzinfo=UTC)


def run_week(client_db, **kw):
    return family_note.run_week(client_db, MONDAY, NOW, sources=["fake"], **kw)


def test_run_week_upserts_the_status_row_with_the_contract_mode_and_reason(fresh):
    plant_alert(fid("e201"), ALPHA, contract.AlertLevel.URGENT, NOW - dt.timedelta(hours=1))
    plant_alert(fid("e202"), BRAVO, contract.AlertLevel.SAME_DAY)
    # Charlie keeps the seeded new flag (f001); Delta gets an open weekly trend alert.
    plant_alert(fid("e203"), DELTA, contract.AlertLevel.WEEKLY_TREND)
    with contract.connect(seeded_url()) as c:
        run_week(c, write=True)
        rules = {who: contract.family_update_mode(c, who, NOW)
                 for who in (ALPHA, BRAVO, CHARLIE, DELTA)}
    for who, mode, reason in (
            (ALPHA, contract.UpdateMode.HOLD, contract.ReasonCode.URGENT_ALERT),
            (BRAVO, contract.UpdateMode.QUIET, contract.ReasonCode.SAME_DAY_ALERT),
            (CHARLIE, contract.UpdateMode.QUIET, contract.ReasonCode.CLINICIAN_FLAG),
            (DELTA, contract.UpdateMode.QUIET, contract.ReasonCode.TREND)):
        row = status_row(who)
        assert row["mode"] == mode, who
        assert row["set_by"] == contract.SetBy.SYSTEM, who
        assert row["reason_code"] == reason, who
        assert row["mode"] == rules[who], who


def test_run_week_gives_normal_with_no_reason_when_nothing_moves_the_mode(fresh):
    change("update clinician_flags set status = 'dismissed' where resident_id = %s", CHARLIE)
    change("delete from alerts where resident_id = any(%s)", [ALPHA, BRAVO, CHARLIE])
    change("delete from family_updates where resident_id = %s", DELTA)
    change("delete from alerts where resident_id = %s", DELTA)
    with contract.connect(seeded_url()) as c:
        run_week(c, write=True)
    for who in (ALPHA, BRAVO, CHARLIE, DELTA):
        row = status_row(who)
        assert row["mode"] == contract.UpdateMode.NORMAL, who
        assert row["set_by"] == contract.SetBy.SYSTEM, who
        assert row["reason_code"] is None, who


def test_run_week_leaves_a_staff_set_status_row_alone(fresh):
    change("update family_update_status set mode = 'hold', set_by = 'staff', "
           "reason_code = 'staff' where resident_id = %s", BRAVO)
    before = status_row(BRAVO)
    with contract.connect(seeded_url()) as c:
        run_week(c, write=True)
    assert status_row(BRAVO) == before


def test_run_week_with_write_false_writes_no_status_row(fresh):
    plant_alert(fid("e204"), ALPHA, contract.AlertLevel.URGENT, NOW - dt.timedelta(hours=1))
    before_status = rows("select * from family_update_status order by resident_id")
    before_notes = rows("select * from family_updates order by id")
    with contract.connect(seeded_url()) as c:
        run_week(c, write=False)
    assert rows("select * from family_update_status order by resident_id") == before_status
    assert rows("select * from family_updates order by id") == before_notes


def test_run_week_creates_a_status_row_when_there_is_none(fresh):
    change("delete from family_update_status where resident_id = %s", BRAVO)
    assert status_row(BRAVO) is None
    with contract.connect(seeded_url()) as c:
        run_week(c, write=True)
    row = status_row(BRAVO)
    assert row is not None and row["set_by"] == contract.SetBy.SYSTEM
    assert row["mode"] == contract.UpdateMode.NORMAL and row["reason_code"] is None


def test_system_reason_matches_the_rule_for_each_kind(fresh):
    with contract.connect(seeded_url()) as c:
        assert actions.system_reason(c, CHARLIE, contract.UpdateMode.QUIET, NOW) == \
            contract.ReasonCode.CLINICIAN_FLAG
        assert actions.system_reason(c, ALPHA, contract.UpdateMode.NORMAL, NOW) is None


# ---------- J5: closing an acknowledged alert ----------

def test_only_acknowledged_alerts_offer_the_close_form(page, fresh):
    client = app()
    needs(client, page)
    acked = section(page, "alert", URGENT_ACK)
    assert acked.get_attribute("data-status") == "acknowledged"
    assert not seen(acked, "acknowledge")
    form = only(acked, "close-alert")
    assert form.get_attribute("method").lower() == "post"
    assert form.get_attribute("action") == f"/alerts/{URGENT_ACK}/close"
    assert form.locator("button[type='submit']").count() == 1
    options = [o.get_attribute("value")
               for o in form.locator('select[name="close_reason"] option').all()
               if o.get_attribute("value")]
    assert options == [str(r) for r in contract.CloseReason]
    open_alert = section(page, "alert", OPEN_SAME_DAY)
    assert open_alert.get_attribute("data-status") == "open"
    assert len(seen(open_alert, "acknowledge")) == 1
    assert not seen(open_alert, "close-alert")
    assert not [e for e in seen(page, "alert") if e.get_attribute("data-id") == CLOSED_ALERT]


def test_closing_an_acknowledged_alert_records_the_person_and_keeps_the_ack(page, fresh):
    before = alert_row(URGENT_ACK)
    client = app()
    response = post(client, f"/alerts/{URGENT_ACK}/close", "close_reason=real")
    assert response.status_code == 303
    assert response.headers["location"] == "/needs-a-person"
    after = alert_row(URGENT_ACK)
    assert after["status"] == contract.AlertStatus.CLOSED
    assert after["close_reason"] == contract.CloseReason.REAL
    assert after["closed_by"] == "dashboard" and after["closed_at"] is not None
    assert after["acknowledged_by"] == before["acknowledged_by"]
    assert after["acknowledged_by"] is not None
    assert after["acknowledged_at"] == before["acknowledged_at"]
    needs(client, page)
    assert not [e for e in seen(page, "alert")
                if e.get_attribute("data-id") == URGENT_ACK]
    assert not seen(page.locator("main"), "close-alert")


def test_acknowledging_then_closing_works_for_each_contract_reason(page, fresh):
    client = app()
    assert post(client, f"/alerts/{OPEN_SAME_DAY}/acknowledge").status_code == 303
    for reason in contract.CloseReason:
        alert_id = fid("e3" + str(list(contract.CloseReason).index(reason)).zfill(2))
        plant_alert(alert_id, BRAVO, contract.AlertLevel.SAME_DAY)
        change("update alerts set status = 'acknowledged', acknowledged_by = 'dashboard', "
               "acknowledged_at = now() where id = %s", alert_id)
        response = post(client, f"/alerts/{alert_id}/close", f"close_reason={reason}")
        assert response.status_code == 303, reason
        row = alert_row(alert_id)
        assert row["status"] == contract.AlertStatus.CLOSED
        assert row["close_reason"] == reason
        assert row["closed_by"] == "dashboard" and row["closed_at"] is not None
        assert row["acknowledged_by"] == "dashboard" and row["acknowledged_at"] is not None


def test_a_close_from_another_origin_is_refused(page, fresh):
    before = alert_row(URGENT_ACK)
    client = app()
    response = post(client, f"/alerts/{URGENT_ACK}/close", "close_reason=real",
                    origin="http://evil.example")
    assert response.status_code == 403
    assert alert_row(URGENT_ACK) == before


@pytest.mark.parametrize("body", ["", "close_reason=", "close_reason=not-a-reason",
                                  "close_reason=open"],
                         ids=["missing", "blank", "unknown", "not a close reason"])
def test_a_close_with_no_valid_reason_is_refused_and_changes_nothing(page, fresh, body):
    before = alert_row(URGENT_ACK)
    client = app()
    response = post(client, f"/alerts/{URGENT_ACK}/close", body)
    assert response.status_code in (400, 422)
    assert alert_row(URGENT_ACK) == before


def test_a_close_of_an_unknown_or_other_source_alert_is_not_found(page, fresh):
    client = app()
    assert post(client, f"/alerts/{uuid.uuid4()}/close", "close_reason=real").status_code == 404
    change("update alerts set data_source = 'sim' where id = %s", URGENT_ACK)
    before = alert_row(URGENT_ACK)
    assert post(client, f"/alerts/{URGENT_ACK}/close", "close_reason=real").status_code == 404
    assert alert_row(URGENT_ACK) == before


def test_an_open_or_closed_alert_is_not_closed_by_the_route(page, fresh):
    client = app()
    before_open, before_closed = alert_row(OPEN_SAME_DAY), alert_row(CLOSED_ALERT)
    assert post(client, f"/alerts/{OPEN_SAME_DAY}/close", "close_reason=real").status_code == 303
    assert alert_row(OPEN_SAME_DAY) == before_open
    assert post(client, f"/alerts/{CLOSED_ALERT}/close", "close_reason=real").status_code == 303
    assert alert_row(CLOSED_ALERT) == before_closed


def test_the_needs_page_keeps_its_mode_banner_with_the_new_forms(page, fresh):
    client = app()
    needs(client, page)
    assert only(page, "mode-banner").inner_text() == "FAKE DATA"
