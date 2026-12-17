# A7 mutant: the event nudges are dropped; only mission goals are nudged.
python3 - <<'PY'
import pathlib

path = pathlib.Path("voice/missions.py")
line = "    out.extend(_event_nudges(context, events, event_goal_ids, turns))\n"
text = path.read_text()
assert text.count(line) == 1, "the mutant no longer matches the code"
path.write_text(text.replace(line, "    # mutant: the event nudge is dropped\n"))
PY
