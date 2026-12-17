#!/usr/bin/env bash
# J1 mutant: mark every saved call completed, even when speech-to-text fails.
# The wrapper must be defined BEFORE the `if __name__ == "__main__": main()` block, or the CLI
# runs the original replay before the wrapper exists (the mutant then survives).
python3 - <<'PY'
import pathlib
p = pathlib.Path("voice/testing/replay_call.py")
text = p.read_text()
wrapper = '''

_replay_once = replay


def replay(conn, resident_id, *args, **kwargs):
    call_id = _replay_once(conn, resident_id, *args, **kwargs)
    with conn.transaction():
        conn.execute("update calls set status = %s where id = %s",
                     [contract.CallStatus.COMPLETED, call_id])
    return call_id

'''
marker = 'if __name__ == "__main__":'
assert marker in text, "replay_call.py lost its __main__ block"
p.write_text(text.replace(marker, wrapper + marker, 1))
PY
