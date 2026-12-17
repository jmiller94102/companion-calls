#!/usr/bin/env bash
# The call-rhythm strip drops its newest call: bubble counts no longer match the rows.
cat >> dashboard/crm.py <<'PY'


_real_bubbles = bubbles


def bubbles(calls, timezone, width=260, height=40):
    ordered = sorted(calls, key=lambda c: (c["scheduled_at"], str(c["id"])))[:-1]
    return _real_bubbles(ordered, timezone, width, height)
PY
