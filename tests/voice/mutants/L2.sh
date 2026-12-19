# L2 mutant: the post-call job never runs when a live call ends (session.process returns early).
python3 - <<'PY'
import pathlib

path = pathlib.Path("voice/session.py")
line = "        return postcall.process_call(self.call_id)\n"
text = path.read_text()
assert text.count(line) == 1, "the mutant no longer matches the code"
path.write_text(text.replace(line, "        return None\n"))
PY
