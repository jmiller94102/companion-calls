"""Journey J4: a clinician flag. Sim-shaped weeks of fake calls carry a planted sustained change
in her speech measures; the weekly flag job raises one new clinician flag only when several
metrics move the same way for two weeks in a row, and the family update moves to quiet with
reason_code clinician_flag. A stable resident, a one-week blip and a single moved metric get
no flag. Staff dismiss the flag on needs-a-person; the status becomes dismissed and the family
mode follows the contract rule; the dismissal survives a reload.

Runs against the app started from HEAD (make verify-journeys), in fake mode. The flag job is
plain code over call_speech_metrics and speech_baselines, so no model and no key is used. The
test reseeds the fake week, plants four fake residents (fa4e ids) in the fake database the app
reads, and removes every planted row afterwards."""
import datetime as dt
import os

import pytest
from playwright.sync_api import sync_playwright

from dashboard import family_note
from db import contract
from tests.contract.seeded import fid, seed_cli

BASE = f"http://127.0.0.1:{os.environ.get('PORT', '8000')}"
UTC = dt.UTC
NOW = dt.datetime(2026, 12, 7, 9, 0, tzinfo=UTC)   # a Monday morning: the weekly job's clock
MONDAY = dt.date(2026, 11, 30)                     # the last complete week, Nov 30 to Dec 6
BASE_START, BASE_END = dt.date(2026, 11, 2), dt.date(2026, 11, 13)
WEEK1 = dt.date(2026, 11, 16)                      # three complete weeks follow the baseline
SUSTAINED_WEEKS = 2                                # the locked rule: two weeks in a row
SEEDED_FLAG = fid("f001")                          # the seed week's one new consented flag

RID, STABLE, BLIP, SINGLE = fid("4a01"), fid("4a02"), fid("4a03"), fid("4a04")
OURS = [RID, STABLE, BLIP, SINGLE]
PREFIX = {RID: "4c", STABLE: "4d", BLIP: "4e", SINGLE: "4f"}

LINE1 = "I love sitting on the porch and watching the birds"
LINE2 = "I picked tomatoes from the garden and shared them with June"
STAMPS = "I went to the, um... the thing, where you get the stamps."
WINDOW = "I sat by the window and watched the birds for a while."
TEA = "I had a quiet morning with my tea."

# What call_speech_metrics holds per call: the baseline window, then one entry per week.
BASELINE = {"long_pause_count": 2, "fillers_per_100w": 1.0, "repeats_across_days": 0}
FLAT = dict(BASELINE)
MOVED = {"long_pause_count": 8, "fillers_per_100w": 3.5, "repeats_across_days": 2}
PAUSE_ONLY = {"long_pause_count": 8, "fillers_per_100w": 1.0, "repeats_across_days": 0}
SCHEDULE = {
    RID: [MOVED, MOVED, MOVED],                    # three metrics, three weeks in a row
    STABLE: [FLAT, FLAT, FLAT],                    # nothing moves
    BLIP: [FLAT, FLAT, MOVED],                     # one week moved: not sustained
    SINGLE: [PAUSE_ONLY, PAUSE_ONLY, PAUSE_ONLY],  # one metric moved: not several
}
# speech_baselines: metric, median, spread (median absolute deviation), from ten baseline calls.
BASELINES = [("long_pause_count", 2.0, 0.5), ("fillers_per_100w", 1.0, 0.25),
             ("repeats_across_days", 0.0, 0.5)]
LINES = [
    [STAMPS, WINDOW, WINDOW, WINDOW, WINDOW, WINDOW, WINDOW],
    [STAMPS, WINDOW, WINDOW, WINDOW, WINDOW, WINDOW, WINDOW],
    [LINE1, LINE2, WINDOW, WINDOW, WINDOW, WINDOW, WINDOW],
]


def at(day, hour=18):
    return dt.datetime.combine(day, dt.time(hour), tzinfo=UTC)


def baseline_days():
    span = (BASE_END - BASE_START).days + 1
    return [BASE_START + dt.timedelta(days=n) for n in range(span)
            if (BASE_START + dt.timedelta(days=n)).weekday() < 5]  # ten weekday calls


def week_days(week):
    return [WEEK1 + dt.timedelta(days=7 * week + n) for n in range(7)]


BASE_DAYS = baseline_days()
assert len(BASE_DAYS) == 10


def plant_resident(c, rid, schedule):
    prefix = PREFIX[rid]
    c.execute("insert into residents (id, first_name, last_name, timezone, data_source) "
              "values (%s, 'Journey', 'Four', 'America/Los_Angeles', 'fake')", [rid])
    for kind, share in ((contract.ConsentKind.SPEECH_ANALYSIS, contract.ShareWith.CLINICIAN),
                        (contract.ConsentKind.FAMILY_UPDATE, contract.ShareWith.FAMILY)):
        c.execute("insert into consents (resident_id, kind, consented, share_with, "
                  "consent_text_version, consented_at) values (%s, %s, true, %s, 'v1', now())",
                  [rid, kind, share])
    c.execute("insert into family_prefs (resident_id, family_name) values (%s, 'Mom')", [rid])
    c.execute("insert into family_recipients (id, resident_id, name, relationship, email, active) "
              "values (%s, %s, 'Daughter Test', 'daughter', 'daughter@example.com', true)",
              [fid(prefix + "90"), rid])
    for metric, median, spread in BASELINES:
        c.execute("insert into speech_baselines (resident_id, metric, median, spread, n_calls, "
                  "window_start_on, window_end_on) values (%s, %s, %s, %s, 10, %s, %s)",
                  [rid, metric, median, spread, BASE_START, BASE_END])
    numbered = [(day, BASELINE, TEA) for day in BASE_DAYS]
    for week in range(3):
        numbered += [(day, schedule[week], line)
                     for day, line in zip(week_days(week), LINES[week])]
    for n, (day, values, line) in enumerate(numbered, start=1):
        call_id, started = fid(f"{prefix}{n:02d}"), at(day)
        c.execute("insert into calls (id, resident_id, data_source, scheduled_at, started_at, "
                  "ended_at, status, end_reason, duration_s) values (%s, %s, 'fake', %s, %s, %s, "
                  "'completed', 'goodbye', 360)",
                  [call_id, rid, started, started, started + dt.timedelta(minutes=6)])
        c.execute("insert into call_speech_metrics (call_id, resident_id, call_started_at, "
                  "features_version, quality_ok, user_speech_seconds, word_count, "
                  "long_pause_count, fillers_per_100w, repeats_across_days) "
                  "values (%s, %s, %s, 'v1', true, 180.0, 300, %s, %s, %s)",
                  [call_id, rid, started, values["long_pause_count"],
                   values["fillers_per_100w"], values["repeats_across_days"]])
        c.execute("insert into turns (call_id, turn_no, speaker, text, started_ms, ended_ms) "
                  "values (%s, 1, 'resident', %s, 1000, 4000)", [call_id, line])


def clean():
    with contract.connect() as c:
        for table in ("clinician_flags", "family_updates", "family_update_status", "alerts",
                      "calls", "speech_baselines", "consents", "family_prefs",
                      "family_recipients"):
            c.execute(f"delete from {table} where resident_id = any(%s)", [OURS])  # calls cascade
        c.execute("delete from residents where id = any(%s)", [OURS])


def reseed():
    r = seed_cli("--reset")
    assert r.returncode == 0, r.stdout + r.stderr


def raise_flags(resident_id):
    """The weekly flag job (B-sim's scoring/flags.py) for one resident, as of NOW."""
    from scoring import flags
    with contract.connect() as c:
        return flags.check_resident(c, resident_id, NOW, write=True)


def run_family_job(resident_id):
    with contract.connect() as c:
        return family_note.run_week(c, MONDAY, NOW, sources=["fake"], resident_id=resident_id,
                                    write=True)


def flags_of(resident_id):
    with contract.connect() as c:
        return c.execute("select * from clinician_flags where resident_id = %s "
                         "order by created_at, id", [resident_id]).fetchall()


def flag_row(flag_id):
    with contract.connect() as c:
        return c.execute("select * from clinician_flags where id = %s", [flag_id]).fetchone()


def status_row(resident_id):
    with contract.connect() as c:
        return c.execute("select * from family_update_status where resident_id = %s",
                         [resident_id]).fetchone()


def note_row(resident_id):
    with contract.connect() as c:
        return c.execute("select * from family_updates where resident_id = %s and week_of = %s",
                         [resident_id, MONDAY]).fetchone()


def mode_rule(resident_id):
    with contract.connect() as c:
        return contract.family_update_mode(c, resident_id, NOW)


@pytest.fixture
def world():
    reseed()
    with contract.connect() as c:
        for rid in OURS:
            plant_resident(c, rid, SCHEDULE[rid])
    yield
    clean()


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


def test_success(world, page, evidence):
    raised = raise_flags(RID)
    rows = flags_of(RID)
    evidence.record("the weekly flag job raises one new flag for the sustained change",
                    isinstance(raised, list) and len(raised) == 1 and len(rows) == 1
                    and str(raised[0]["id"]) == str(rows[0]["id"]))
    flag = rows[0]
    evidence.record("the flag is new, fake, and sustained for at least two weeks",
                    flag["status"] == contract.FlagStatus.NEW
                    and flag["data_source"] == contract.DataSource.FAKE
                    and isinstance(flag["weeks_sustained"], int)
                    and flag["weeks_sustained"] >= SUSTAINED_WEEKS)
    metrics = flag["metrics"]
    moved = [name for name in MOVED if isinstance(metrics, dict) and name in metrics
             and isinstance(metrics[name], dict)
             and float(metrics[name]["now"]) > float(metrics[name]["baseline"])]
    evidence.record("the flag names several moved metrics, each with a baseline and a now",
                    isinstance(metrics, dict) and len(moved) >= 2
                    and all(isinstance(v, dict) and {"baseline", "now"} <= set(v)
                            for v in metrics.values()))
    with contract.connect() as c:
        said = {str(r["call_id"]): r["text"] for r in c.execute(
            "select call_id, text from turns where speaker = 'resident' and call_id in "
            "(select id from calls where resident_id = %s)", [RID]).fetchall()}
    excerpts = flag["excerpts"]
    evidence.record("the flag quotes her own words, each tied to a call of hers",
                    isinstance(excerpts, list) and len(excerpts) >= 1
                    and all(isinstance(e, dict) and str(e.get("call_id")) in said
                            and isinstance(e.get("turn_no"), int)
                            and isinstance(e.get("quote"), str) and e["quote"].strip()
                            and e["quote"].strip().lower() in said[str(e["call_id"])].lower()
                            for e in excerpts))
    evidence.record("the flag carries a summary for the clinician",
                    isinstance(flag["summary"], str) and flag["summary"].strip() != "")
    again = raise_flags(RID)
    evidence.record("running the job again for the same week raises no second flag",
                    isinstance(again, list) and again == [] and len(flags_of(RID)) == 1)

    run_family_job(RID)
    status = status_row(RID)
    evidence.record("the family update moves to quiet with reason_code clinician_flag",
                    status is not None and status["mode"] == contract.UpdateMode.QUIET
                    and status["set_by"] == contract.SetBy.SYSTEM
                    and status["reason_code"] == contract.ReasonCode.CLINICIAN_FLAG)
    note = note_row(RID)
    evidence.record("the week's note is stored as a quiet draft",
                    note is not None and note["mode"] == contract.UpdateMode.QUIET
                    and note["status"] == contract.UpdateStatus.DRAFT)
    evidence.record("the contract rule gives quiet while the flag is new",
                    mode_rule(RID) == contract.UpdateMode.QUIET)

    response = page.goto(BASE + "/needs-a-person")
    evidence.record("the needs-a-person page answers 200", response.status == 200)
    evidence.record("the new flag shows, and no other new flag besides the seed week's",
                    sorted(shown(page, "clinician-flag")) == sorted([SEEDED_FLAG, str(flag["id"])]))
    el = card(page, "clinician-flag", str(flag["id"]))
    evidence.record("her flag card is listed once", el.count() == 1)
    text = el.inner_text()
    lower = text.lower()
    evidence.record("the card says changes in conversation, not a diagnosis",
                    "changes in conversation" in lower and "not a diagnosis" in lower)
    evidence.record("the card shows a moved metric with its baseline and now",
                    "long pause count" in lower and "baseline" in lower and "now" in lower)
    evidence.record("the card quotes her words with their turn",
                    all(e["quote"] in text for e in excerpts)
                    and f"turn {excerpts[0]['turn_no']}" in lower)
    evidence.record("the flag card offers Dismiss", el.get_by_test_id("dismiss").count() == 1)
    evidence.screenshot(page, "flag-raised")
    page.goto(BASE + "/family")
    section = page.locator(f'[data-testid="resident"][data-id="{RID}"]')
    evidence.record("the staff page shows her family update in quiet mode",
                    section.count() == 1 and section.get_attribute("data-mode") == "quiet")
    evidence.screenshot(page, "family-quiet")
    evidence.save(17)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])


def test_empty(world, page, evidence):
    raised = {rid: raise_flags(rid) for rid in (STABLE, BLIP, SINGLE)}
    evidence.record("a stable resident gets no flag",
                    isinstance(raised[STABLE], list) and raised[STABLE] == []
                    and flags_of(STABLE) == [])
    evidence.record("one moved week is not sustained and gets no flag",
                    raised[BLIP] == [] and flags_of(BLIP) == [])
    evidence.record("one moved metric, even for three weeks, is not several and gets no flag",
                    raised[SINGLE] == [] and flags_of(SINGLE) == [])
    run_family_job(STABLE)
    status = status_row(STABLE)
    evidence.record("the stable resident's family update stays normal with no reason code",
                    status is not None and status["mode"] == contract.UpdateMode.NORMAL
                    and status["set_by"] == contract.SetBy.SYSTEM
                    and status["reason_code"] is None)
    evidence.record("the contract rule gives normal for the stable resident",
                    mode_rule(STABLE) == contract.UpdateMode.NORMAL)
    page.goto(BASE + "/needs-a-person")
    evidence.record("needs-a-person shows only the seed week's flag, none for the planted ones",
                    shown(page, "clinician-flag") == [SEEDED_FLAG])
    page.goto(BASE + "/family")
    section = page.locator(f'[data-testid="resident"][data-id="{STABLE}"]')
    evidence.record("the staff page shows the stable resident in normal mode",
                    section.count() == 1 and section.get_attribute("data-mode") == "normal")
    evidence.screenshot(page, "stable-normal")
    evidence.save(7)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])


def test_cancel(world, page, evidence):
    raise_flags(RID)
    run_family_job(RID)
    rows = flags_of(RID)
    evidence.record("the flag job raised the flag before the dismissal",
                    len(rows) == 1 and rows[0]["status"] == contract.FlagStatus.NEW)
    flag = rows[0]
    page.goto(BASE + "/needs-a-person")
    el = card(page, "clinician-flag", str(flag["id"]))
    evidence.record("the new flag is listed with Dismiss",
                    el.count() == 1 and el.get_by_test_id("dismiss").count() == 1)
    evidence.record("her family update is quiet before the dismissal",
                    status_row(RID)["mode"] == contract.UpdateMode.QUIET)
    with page.expect_navigation():
        el.get_by_test_id("dismiss").click()
    evidence.record("after dismissing, the flag no longer shows on needs-a-person",
                    card(page, "clinician-flag", str(flag["id"])).count() == 0
                    and shown(page, "clinician-flag") == [SEEDED_FLAG])
    row = flag_row(flag["id"])
    evidence.record("the database marks the flag dismissed",
                    row is not None and row["status"] == contract.FlagStatus.DISMISSED)
    evidence.record("the database records who dismissed it and when",
                    row["reviewed_by"] == "dashboard" and row["reviewed_at"] is not None)
    evidence.record("the flag row is kept, with its metrics, excerpts and weeks",
                    row["metrics"] == flag["metrics"] and row["excerpts"] == flag["excerpts"]
                    and row["weeks_sustained"] == flag["weeks_sustained"])
    status = status_row(RID)
    evidence.record("the family mode follows the contract rule back to normal, no reason code",
                    status is not None and status["mode"] == contract.UpdateMode.NORMAL
                    and status["reason_code"] is None
                    and status["set_by"] == contract.SetBy.SYSTEM
                    and mode_rule(RID) == contract.UpdateMode.NORMAL)
    evidence.screenshot(page, "flag-dismissed")
    evidence.save(8)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])


def test_reload(world, page, evidence):
    raise_flags(RID)
    run_family_job(RID)
    rows = flags_of(RID)
    evidence.record("the flag job raised the flag before the dismissal",
                    len(rows) == 1 and rows[0]["status"] == contract.FlagStatus.NEW)
    flag = rows[0]
    page.goto(BASE + "/needs-a-person")
    el = card(page, "clinician-flag", str(flag["id"]))
    with page.expect_navigation():
        el.get_by_test_id("dismiss").click()
    evidence.record("the flag is dismissed before the reload",
                    card(page, "clinician-flag", str(flag["id"])).count() == 0
                    and flag_row(flag["id"])["status"] == contract.FlagStatus.DISMISSED)
    page.reload()
    evidence.record("after a reload the dismissed flag is still gone from needs-a-person",
                    card(page, "clinician-flag", str(flag["id"])).count() == 0
                    and shown(page, "clinician-flag") == [SEEDED_FLAG])
    evidence.record("after a reload only the seed week's flag still offers Dismiss",
                    page.locator('[data-testid="dismiss"]').count() == 1)
    row = flag_row(flag["id"])
    evidence.record("after a reload the database still says dismissed, with who and when",
                    row["status"] == contract.FlagStatus.DISMISSED
                    and row["reviewed_by"] == "dashboard" and row["reviewed_at"] is not None)
    status = status_row(RID)
    evidence.record("after a reload the family mode is still normal by the contract rule",
                    status is not None and status["mode"] == contract.UpdateMode.NORMAL
                    and status["reason_code"] is None
                    and mode_rule(RID) == contract.UpdateMode.NORMAL)
    evidence.screenshot(page, "dismissed-after-reload")
    evidence.save(6)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])
