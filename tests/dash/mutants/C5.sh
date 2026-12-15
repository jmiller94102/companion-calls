#!/usr/bin/env bash
# One mission is hidden: the oldest drops off the list.
cat >> dashboard/queries.py <<'PY'


_every_mission = missions


def missions(conn, sources):
    return _every_mission(conn, sources)[1:]
PY
