"""Every dashboard write. CONTRACT.md lets C-dash set only an alert's acknowledge and close
columns; closing is not built yet."""
from db.contract import AlertStatus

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
