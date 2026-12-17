# A5 mutant: remove the scam phrase list, so scam talk is never flagged.
python3 - <<'PY'
import pathlib

path = pathlib.Path("voice/guardrails.py")
text = path.read_text()
start = text.index("SCAM_PHRASES = (")
end = text.index("\n)\n", start) + len("\n)\n")
path.write_text(text[:start] + "SCAM_PHRASES = ()\n" + text[end:])
PY
