# L3 mutant: ELEVENLABS_PAUSE_STYLE=punctuation is ignored, so break tags reach ElevenLabs again.
python3 - <<'PY'
import pathlib

path = pathlib.Path("voice/providers.py")
line = '    if tts_provider() == "elevenlabs" and pause_style() == "punctuation":\n'
text = path.read_text()
assert text.count(line) == 1, "the mutant no longer matches the code"
path.write_text(text.replace(
    line, '    if tts_provider() == "elevenlabs" and pause_style() == "ignored":\n'))
PY
