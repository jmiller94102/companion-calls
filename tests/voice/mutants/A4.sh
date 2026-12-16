# A4 mutant: the calls are saved without her turns.
python3 - <<'PY'
import pathlib

path = pathlib.Path("voice/testing/replay_call.py")
line = "        rows.append(row)\n"
text = path.read_text()
assert text.count(line) == 1, "the mutant no longer matches the code"
path.write_text(text.replace(line, "        if turn[\"role\"] != contract.Speaker.RESIDENT:\n            rows.append(row)\n"))
PY
