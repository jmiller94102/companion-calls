"""Every dashboard read. Each query takes the sources this mode may show
(db.contract.readable_sources) and filters on them, so fake rows never reach a live page."""
from db.contract import AlertStatus


def residents(conn, sources):
    return conn.execute("select * from residents where data_source = any(%s) order by first_name",
                        [sources]).fetchall()


def calls(conn, sources):
    return conn.execute("select * from calls where data_source = any(%s) order by scheduled_at desc",
                        [sources]).fetchall()


def alerts(conn, sources):
    return conn.execute("select * from alerts where data_source = any(%s) and status <> %s "
                        "order by created_at desc", [sources, AlertStatus.CLOSED]).fetchall()


def call(conn, sources, call_id):
    return conn.execute("select * from calls where data_source = any(%s) and id = %s",
                        [sources, call_id]).fetchone()
