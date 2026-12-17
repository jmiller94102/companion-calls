# A2 mutant: save the turns without their speaker.
python3 - <<'PY'
import pathlib

path = pathlib.Path("voice/testing/replay_call.py")
line = '"speaker": turn["role"],'
text = path.read_text()
assert line in text, "the mutant no longer matches the code"
path.write_text(text.replace(line, ""))
PY
