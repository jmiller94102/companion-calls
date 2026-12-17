# A9 mutant: the director ignores the one-steer-per-call rule and steers on every stall.
python3 - <<'PY'
import pathlib

path = pathlib.Path("voice/director.py")
line = "        goal_id = None if _steered_before(turns) else _open_goal(context)\n"
text = path.read_text()
assert text.count(line) == 1, "the mutant no longer matches the code"
path.write_text(text.replace(line, "        goal_id = _open_goal(context)\n"))
PY
