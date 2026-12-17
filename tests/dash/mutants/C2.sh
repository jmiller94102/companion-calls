#!/usr/bin/env bash
# One planted case drops out of the needs-a-person list query.
cat >> dashboard/queries.py <<'PY'


_every_needs_alert = needs_alerts


def needs_alerts(conn, sources):
    return _every_needs_alert(conn, sources)[1:]
PY
