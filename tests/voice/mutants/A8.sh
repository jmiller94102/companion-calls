# A8 mutant: the replay marker is skipped; the replayed call is saved with no marker.
python3 - <<'PY'
import pathlib

path = pathlib.Path("voice/testing/demo_replay.py")
line = "        summary=REPLAY_MARKER,\n"
text = path.read_text()
assert text.count(line) == 1, "the mutant no longer matches the code"
path.write_text(text.replace(line, "        summary=None,  # mutant: replay marker skipped\n"))
PY
