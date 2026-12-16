#!/usr/bin/env bash
# J1 mutant: mark every saved call completed, even when speech-to-text fails.
cat >> voice/testing/replay_call.py <<'PY'


_replay_once = replay


def replay(conn, resident_id, *args, **kwargs):
    call_id = _replay_once(conn, resident_id, *args, **kwargs)
    with conn.transaction():
        conn.execute("update calls set status = %s where id = %s",
                     [contract.CallStatus.COMPLETED, call_id])
    return call_id
PY
