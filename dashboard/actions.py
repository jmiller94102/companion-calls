"""Every dashboard write. CONTRACT.md lets C-dash set only an alert's acknowledge and close
columns, a clinician flag's review columns and its own family update status."""
import datetime as dt

from db import contract
from db.contract import (AlertLevel, AlertStatus, CloseReason, FlagStatus, ReasonCode, SetBy,
                         UpdateMode)

STAFF = "dashboard"  # there is no sign-in yet, so there is no person's name to record


def acknowledge(conn, sources, alert_id):
    """Open becomes acknowledged; anything else is left alone. False if there is no such alert."""
    where = "where id = %s and data_source = any(%s)"
    if not conn.execute("select 1 from alerts " + where, [alert_id, sources]).fetchone():
        return False
    conn.execute("update alerts set status = %s, acknowledged_by = %s, acknowledged_at = now() "
                 + where + " and status = %s",
                 [AlertStatus.ACKNOWLEDGED, STAFF, alert_id, sources, AlertStatus.OPEN])
    return True


def lift_hold(conn, sources, resident_id, contacted_at):
    """A hold lifts only with a contact time: the row becomes normal, set by staff, with when a
    coordinator spoke with the family. False if the resident is not in this mode's sources."""
    where = "where id = %s and data_source = any(%s)"
    if not conn.execute("select 1 from residents " + where, [resident_id, sources]).fetchone():
        return False
    conn.execute(
        "insert into family_update_status (resident_id, mode, set_by, reason_code, "
        "family_contacted_at, updated_at) values (%s, %s, %s, null, %s, now()) "
        "on conflict (resident_id) do update set mode = excluded.mode, "
        "set_by = excluded.set_by, reason_code = null, "
        "family_contacted_at = excluded.family_contacted_at, updated_at = now()",
        [resident_id, UpdateMode.NORMAL, SetBy.STAFF, contacted_at])
    return True


def close_alert(conn, sources, alert_id, reason):
    """A person closes an acknowledged alert with a reason from the contract; the acknowledge
    columns stay. False if there is no such alert in this mode's sources."""
    where = "where id = %s and data_source = any(%s)"
    if not conn.execute("select 1 from alerts " + where, [alert_id, sources]).fetchone():
        return False
    conn.execute("update alerts set status = %s, close_reason = %s, closed_by = %s, "
                 "closed_at = now() " + where + " and status = %s",
                 [AlertStatus.CLOSED, CloseReason(reason), STAFF, alert_id, sources,
                  AlertStatus.ACKNOWLEDGED])
    return True


def system_reason(conn, resident_id, mode, now=None):
    """The reason code that goes with the contract's mode at now: urgent_alert for a hold from an
    urgent alert in the last 7 days, clinician_flag for a new flag, same_day_alert or trend for an
    open alert, and None when nothing moves the mode."""
    now = now or dt.datetime.now(dt.UTC)
    args = {"r": resident_id, "now": now, "since": now - dt.timedelta(days=7),
            "urgent": AlertLevel.URGENT, "new": FlagStatus.NEW, "closed": AlertStatus.CLOSED,
            "same_day": AlertLevel.SAME_DAY, "trend": AlertLevel.WEEKLY_TREND}
    row = conn.execute(
        "select "
        "exists (select 1 from alerts where resident_id = %(r)s and level = %(urgent)s "
        "  and created_at > %(since)s and created_at <= %(now)s) as urgent, "
        "exists (select 1 from clinician_flags where resident_id = %(r)s and status = %(new)s) "
        "  as flag_new, "
        "exists (select 1 from alerts where resident_id = %(r)s and status <> %(closed)s "
        "  and level = %(same_day)s) as same_day, "
        "exists (select 1 from alerts where resident_id = %(r)s and status <> %(closed)s "
        "  and level = %(trend)s) as trend", args).fetchone()
    urgent, flag_new, same_day, trend = (row["urgent"], row["flag_new"], row["same_day"],
                                         row["trend"])
    if mode == UpdateMode.HOLD and urgent:
        return ReasonCode.URGENT_ALERT
    if mode == UpdateMode.QUIET:
        if flag_new:
            return ReasonCode.CLINICIAN_FLAG
        if same_day:
            return ReasonCode.SAME_DAY_ALERT
        if trend:
            return ReasonCode.TREND
    return None


def write_system_status(conn, resident_id, mode, reason_code):
    """Store the contract's family update mode for a resident, set by system. A row staff set is
    left alone: only a coordinator lifts a staff hold. False when the row was left alone."""
    row = conn.execute("select set_by from family_update_status where resident_id = %s",
                       [resident_id]).fetchone()
    if row and row["set_by"] == SetBy.STAFF:
        return False
    conn.execute(
        "insert into family_update_status (resident_id, mode, set_by, reason_code, updated_at) "
        "values (%s, %s, %s, %s, now()) "
        "on conflict (resident_id) do update set mode = excluded.mode, "
        "set_by = excluded.set_by, reason_code = excluded.reason_code, updated_at = now()",
        [resident_id, mode, SetBy.SYSTEM, reason_code])
    return True


def refresh_system_status(conn, resident_id, now=None):
    """After a flag is dismissed: the mode follows the contract rule again, set by system, with no
    reason code. A staff-set row is left alone."""
    mode = contract.family_update_mode(conn, resident_id, now)
    return write_system_status(conn, resident_id, mode, None)


def dismiss_flag(conn, sources, flag_id):
    """A new clinician flag becomes dismissed, with who and when; the row is kept. The resident's
    family update status follows the contract rule again. False if no such flag in the sources."""
    where = "where id = %s and data_source = any(%s)"
    row = conn.execute("select resident_id from clinician_flags " + where,
                       [flag_id, sources]).fetchone()
    if not row:
        return False
    cur = conn.execute("update clinician_flags set status = %s, reviewed_by = %s, "
                       "reviewed_at = now() " + where + " and status = %s",
                       [FlagStatus.DISMISSED, STAFF, flag_id, sources, FlagStatus.NEW])
    if cur.rowcount:
        refresh_system_status(conn, row["resident_id"])
    return True
