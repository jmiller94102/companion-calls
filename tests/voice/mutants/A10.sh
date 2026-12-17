# A10 mutant: SPEAKING_STYLE defaults to natural (off is no longer the default).
python3 - <<'PY'
import pathlib

path = pathlib.Path("voice/style.py")
line = '    if value in OFF:\n        return ""\n'
text = path.read_text()
assert text.count(line) == 1, "the mutant no longer matches the code"
path.write_text(text.replace(line, '    if value in OFF:\n        return NATURAL\n'))
PY
