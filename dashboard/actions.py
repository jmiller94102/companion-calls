"""Every dashboard write. CONTRACT.md lets C-dash set only an alert's acknowledge and close
columns (closing is not built yet) and its own family update status override."""
from db.contract import AlertStatus, SetBy, UpdateMode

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
