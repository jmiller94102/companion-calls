#!/usr/bin/env bash
# The conversation card swaps the resident and companion speaking-time metrics.
cat >> dashboard/crm.py <<'PY'


_real_tracks = call_tracks


def call_tracks(turns, duration_s=None):
    found = _real_tracks(turns, duration_s)
    if found:
        metrics = found["metrics"]
        metrics[1]["value"], metrics[2]["value"] = metrics[2]["value"], metrics[1]["value"]
    return found
PY
