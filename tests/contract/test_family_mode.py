"""Milestone 02: the family update mode is picked by code (CONTRACT.md, "Update mode rule")."""
import datetime as dt
import itertools

import pytest

from db import contract
from tests.contract.seeded import PLANTED, fid, seeded_url

AS_OF = dt.datetime.fromisoformat(PLANTED["as_of"])
# urgent in 7 days, new flag, open same_day or trend, staff mode, previous note -> mode
TABLE = [
    (False, False, False, None, None, "normal"),
    (False, False, False, None, "normal", "normal"),
    (False, False, False, None, "quiet", "normal"),
    (False, False, False, None, "hold", "quiet"),
    (False, False, False, "normal", None, "normal"),
    (False, False, False, "quiet", None, "quiet"),
    (False, False, False, "hold", None, "hold"),
    (False, True, False, None, None, "quiet"),
    (False, False, True, None, None, "quiet"),
    (False, True, True, "normal", "hold", "quiet"),
    (False, True, False, "hold", None, "hold"),
    (True, False, False, None, None, "hold"),
    (True, True, True, "normal", "normal", "hold"),
    (True, False, False, "quiet", "hold", "hold"),
]


@pytest.mark.parametrize("urgent,flag,open_,staff,previous,want", TABLE)
def test_truth_table(urgent, flag, open_, staff, previous, want):
    assert contract.family_mode_rule(urgent, flag, open_, staff, previous) == want


def test_no_input_ever_weakens_a_hold_or_a_staff_setting():
    rank = {"normal": 0, "quiet": 1, "hold": 2}
    modes = [None, "normal", "quiet", "hold"]
    for urgent, flag, open_, staff, previous in itertools.product(
            [False, True], [False, True], [False, True], modes, modes):
        got = contract.family_mode_rule(urgent, flag, open_, staff, previous)
        assert (got == "hold") == (urgent or staff == "hold")
        assert rank[got] >= rank[staff or "normal"]


def test_each_seeded_resident():
    with contract.connect(seeded_url()) as c:
        got = {r: contract.family_update_mode(c, r, AS_OF) for r in PLANTED["family_modes"]}
    assert got == PLANTED["family_modes"]


def test_database_inputs():
    alpha = fid("a001")
    alert = {"resident_id": alpha, "level": "urgent", "kind": "scam", "source": "live_check",
             "status": "closed"}
    with contract.connect(seeded_url()) as c:
        def mode():
            return contract.family_update_mode(c, alpha, AS_OF)

        contract.insert(c, "alerts", dict(alert, id=fid("9901"),
                                          created_at=AS_OF - dt.timedelta(days=8)))
        assert mode() == "normal"
        contract.insert(c, "alerts", dict(alert, id=fid("9902"),
                                          created_at=AS_OF - dt.timedelta(days=6)))
        assert mode() == "hold"
        c.rollback()
        c.execute("update family_update_status set mode = 'hold', set_by = 'staff' "
                  "where resident_id = %s", [alpha])
        assert mode() == "hold"
        c.rollback()


@pytest.mark.parametrize("flag,open_", [(True, False), (False, True)])
def test_staff_normal_never_overrides_a_computed_quiet(flag, open_):
    assert contract.family_mode_rule(False, flag, open_, "normal", None) == "quiet"


def test_all_128_cases():
    modes = [None, "normal", "quiet", "hold"]
    cases = list(itertools.product([False, True], [False, True], [False, True], modes, modes))
    for urgent, flag, open_, staff, previous in cases:
        if urgent or staff == "hold":
            want = "hold"
        elif flag or open_ or staff == "quiet" or previous == "hold":
            want = "quiet"
        else:
            want = "normal"
        got = contract.family_mode_rule(urgent, flag, open_, staff, previous)
        assert got == want, (urgent, flag, open_, staff, previous)
    assert len(cases) == 128


# ---------- each database input alone, on a resident with nothing else ----------

ALPHA = fid("a001")


@pytest.fixture
def db():
    with contract.connect(seeded_url()) as c:
        c.execute("delete from family_updates where resident_id = %s", [ALPHA])
        yield c
        c.rollback()


def mode_of_alpha(c):
    return contract.family_update_mode(c, ALPHA, AS_OF)


def test_alpha_alone_is_normal(db):
    assert mode_of_alpha(db) == "normal"


@pytest.mark.parametrize("level,status,want", [
    ("same_day", "open", "quiet"), ("same_day", "acknowledged", "quiet"),
    ("weekly_trend", "open", "quiet"), ("same_day", "closed", "normal"),
    ("system", "open", "normal")])
def test_an_alert_alone(db, level, status, want):
    contract.insert(db, "alerts", {"id": fid("9911"), "resident_id": ALPHA, "level": level,
                                   "kind": "sentiment_drop", "source": "trend_job",
                                   "status": status,
                                   "created_at": AS_OF - dt.timedelta(days=30)})
    assert mode_of_alpha(db) == want


@pytest.mark.parametrize("status,want", [("new", "quiet"), ("reviewed", "normal"),
                                         ("dismissed", "normal")])
def test_a_flag_alone(db, status, want):
    contract.insert(db, "clinician_flags", {"id": fid("9912"), "resident_id": ALPHA,
                                            "metrics": {}, "excerpts": [], "status": status})
    assert mode_of_alpha(db) == want


@pytest.mark.parametrize("set_by,want", [("staff", "quiet"), ("system", "normal")])
def test_only_a_staff_setting_counts(db, set_by, want):
    db.execute("update family_update_status set mode = 'quiet', set_by = %s "
               "where resident_id = %s", [set_by, ALPHA])
    assert mode_of_alpha(db) == want


@pytest.mark.parametrize("week,previous,want", [
    ("2026-11-30", "hold", "quiet"), ("2026-11-30", "quiet", "normal"),
    ("2026-12-07", "hold", "normal")])  # this week's own note is not the previous one
def test_the_note_after_a_hold(db, week, previous, want):
    contract.insert(db, "family_updates", {"id": fid("9913"), "resident_id": ALPHA,
                                           "week_of": week, "mode": previous,
                                           "status": "skipped_hold"})
    assert mode_of_alpha(db) == want


@pytest.mark.parametrize("older,newer,want", [("hold", "quiet", "normal"),
                                              ("quiet", "hold", "quiet")])
def test_only_the_newest_earlier_note_counts(db, older, newer, want):
    for key, week, mode in [("9915", "2026-11-23", older), ("9916", "2026-11-30", newer)]:
        contract.insert(db, "family_updates", {"id": fid(key), "resident_id": ALPHA,
                                               "week_of": week, "mode": mode, "status": "sent"})
    assert mode_of_alpha(db) == want


@pytest.mark.parametrize("setting", ["hold", "quiet"])
def test_a_staff_setting_reaches_only_its_own_resident(db, setting):
    other = fid("a002")
    db.execute("update family_update_status set mode = %s, set_by = 'staff' "
               "where resident_id = %s", [setting, other])
    assert contract.family_update_mode(db, other, AS_OF) == setting
    assert mode_of_alpha(db) == "normal"


@pytest.mark.parametrize("days_later", [1, 2, 3, 4, 5, 6])
def test_after_a_hold_any_day_of_the_week(db, days_later):
    """This week's own note, already written, never hides last week's hold."""
    for key, week, mode in [("9917", "2026-11-30", "hold"), ("9918", "2026-12-07", "normal")]:
        contract.insert(db, "family_updates", {"id": fid(key), "resident_id": ALPHA,
                                               "week_of": week, "mode": mode, "status": "draft"})
    now = AS_OF + dt.timedelta(days=days_later)
    assert AS_OF.date() == dt.date(2026, 12, 7) and AS_OF.weekday() == 0
    assert contract.family_update_mode(db, ALPHA, now) == "quiet"


def test_an_urgent_alert_after_the_note_does_not_hold_it(db):
    contract.insert(db, "alerts", {"id": fid("9919"), "resident_id": ALPHA, "level": "urgent",
                                   "kind": "scam", "source": "live_check", "status": "closed",
                                   "created_at": AS_OF + dt.timedelta(days=1)})
    assert mode_of_alpha(db) == "normal"
