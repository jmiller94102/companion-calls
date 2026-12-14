# A1 mutant: strip the filler words before the transcript is returned (and so before saving).
cat >> voice/stt.py <<'PY'


_unmutated = transcribe


def transcribe(*args, **kwargs):
    result = _unmutated(*args, **kwargs)
    words = [w for w in result.words if not w.filler]
    return type(result)(text=" ".join(w.word for w in words), words=words)
PY
