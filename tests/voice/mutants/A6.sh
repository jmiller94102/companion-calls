# A6 mutant: the director always picks follow up, whatever she said.
python3 - <<'PY'
import pathlib

path = pathlib.Path("voice/director.py")
line = "    move, reason, goal = _choose(context, turns)\n"
text = path.read_text()
assert text.count(line) == 1, "the mutant no longer matches the code"
path.write_text(text.replace(line, "    move, reason, goal = contract.Move.FOLLOW_UP, \"she said something\", None\n"))
PY
