# L1 mutant: a saved turn's interrupted flag is never written (on_update drops the field).
python3 - <<'PY'
import pathlib

path = pathlib.Path("voice/session.py")
line = '                [row.get("reply_delay_ms"), row.get("interrupted"), self.call_id, row["turn_no"]])'
text = path.read_text()
assert text.count(line) == 1, "the mutant no longer matches the code"
path.write_text(text.replace(
    line, '                [row.get("reply_delay_ms"), None, self.call_id, row["turn_no"]])'))
PY
