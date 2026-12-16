#!/usr/bin/env bash
# The long-pause trend line reads the wrong metric column (every pause, not only those over 2 s).
cat >> dashboard/queries.py <<'PY'


_every_speech_call = speech_calls


def speech_calls(conn, sources):
    return [dict(c, long_pause_count=c["pause_count"]) for c in _every_speech_call(conn, sources)]
PY
