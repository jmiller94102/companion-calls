#!/usr/bin/env bash
# Seed rows leak into live mode: a live page also reads the fake rows.
cat >> dashboard/queries.py <<'PY'


_live_calls = live_calls


def live_calls(conn, sources):
    return _live_calls(conn, list(sources) + (["fake"] if "live" in sources else []))
PY
