#!/usr/bin/env bash
# 06 mutant: the pipeline skips saving her (resident) turns, so a live call is saved with only
# the companion's turns. The check rebuilds the saved rows with the pipeline's turn builder and
# finds her turns missing.
python3 - <<'PY'
import pathlib

path = pathlib.Path("voice/testing/replay_call.py")
line = "        rows.append(row)\n"
text = path.read_text()
assert text.count(line) == 1, "the mutant no longer matches the code"
path.write_text(text.replace(line, "        if turn[\"role\"] != contract.Speaker.RESIDENT:\n            rows.append(row)\n"))
PY
