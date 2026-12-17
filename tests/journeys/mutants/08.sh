#!/usr/bin/env bash
# An acknowledged alert reads back as open: after a reload the acknowledged state is gone.
cat >> dashboard/queries.py <<'PY'


_alerts = alerts


def alerts(conn, sources):
    return [dict(a, status=AlertStatus.OPEN) if a["status"] == AlertStatus.ACKNOWLEDGED else a
            for a in _alerts(conn, sources)]
PY
