"""A1: golden audio through speech-to-text.

voice/stt.py: transcribe(wav_path, key_name="DEEPGRAM_API_KEY", transport=None) returns an object
with .text (fillers kept) and .words (db.contract.Word). Failures raise stt.STTError without the key.

The replay tests fake only the network, with the replies in tests/voice/recorded/. The live test
calls Deepgram. The reference text is the fallback script the clips were spoken from."""
import hashlib
import importlib
import json
import os
import pathlib
import re
import traceback

import httpx
import jiwer
import pytest
from num2words import num2words

from db.contract import Word

ROOT = pathlib.Path(__file__).resolve().parents[2]
GOLDEN = ROOT / "fixtures/golden"
CLIPS = json.loads((GOLDEN / "scripts/fallback.json").read_text())["clips"]
MAX_WER = 0.15
MIN_FILLER_RECALL = 0.80
MIN_FILLER_PRECISION = 0.80
MIN_CLIPS = 3
FILLERS = {"um", "uh"}
DUMMY = "dummy-value-not-a-key"


def speech_to_text():
    """Imported per test, so the check collects and fails before voice/stt.py exists."""
    return importlib.import_module("voice.stt")


def normalize(text):
    text = re.sub(r"\d+", lambda m: f" {num2words(int(m.group()))} ", text.lower().replace("’", "'"))
    return [t.strip("'") for t in re.sub(r"[^a-z' ]", " ", text).split() if t.strip("'")]


def recorded(clip):
    return json.loads((ROOT / "tests/voice/recorded" / f"a1_{pathlib.Path(clip['file']).stem}.json").read_text())


def replay(clip, monkeypatch):
    """Runs transcribe on the clip with Deepgram's recorded reply. Returns (result, request)."""
    saved, seen = recorded(clip), []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=saved["response"])

    monkeypatch.setenv("DEEPGRAM_API_KEY", DUMMY)
    result = speech_to_text().transcribe(GOLDEN / clip["file"], transport=httpx.MockTransport(handler))
    assert len(seen) == 1
    return result, seen[0]


def check_thresholds(results):
    """results: [(clip, transcript)]. WER and timestamps per clip, filler scores over all."""
    labeled = found = flagged = 0
    for clip, result in results:
        name = clip["file"]
        ref = normalize(clip["text"])
        hyp = []  # (token, flagged as filler)
        for w in result.words:
            assert isinstance(w, Word), f"{name}: words must be db.contract.Word"
            tokens = normalize(w.word)
            assert w.filler == (tokens in (["um"], ["uh"])), f"{name}: wrong filler flag on {w.word!r}"
            hyp += [(t, w.filler) for t in tokens]
        heard = [t for t, _ in hyp]
        wer = jiwer.wer(" ".join(ref), " ".join(heard))
        assert wer <= MAX_WER, f"{name}: word error rate {wer:.3f} > {MAX_WER}"
        assert normalize(result.text) == heard, f"{name}: text and words disagree"

        labeled += sum(t in FILLERS for t in ref)
        flagged += sum(f for _, f in hyp)
        for chunk in jiwer.process_words(" ".join(ref), " ".join(heard)).alignments[0]:
            if chunk.type in ("equal", "substitute"):
                for i, j in zip(range(chunk.ref_start_idx, chunk.ref_end_idx),
                                range(chunk.hyp_start_idx, chunk.hyp_end_idx)):
                    found += ref[i] in FILLERS and hyp[j][1]

        last_start = last_end = 0
        for w in result.words:
            assert 0 <= w.start_ms < w.end_ms, f"{name}: no usable timestamp on {w.word!r}"
            assert w.start_ms >= last_start and w.end_ms >= last_end, f"{name}: time goes back at {w.word!r}"
            last_start, last_end = w.start_ms, w.end_ms
    assert labeled > 0
    assert found / labeled >= MIN_FILLER_RECALL, f"found {found} of {labeled} labeled fillers"
    assert found / flagged >= MIN_FILLER_PRECISION, f"{flagged} words flagged, only {found} are fillers"


def test_enough_clips():
    assert len(CLIPS) >= MIN_CLIPS
    assert len({c["file"] for c in CLIPS}) == len(CLIPS)
    assert all((GOLDEN / c["file"]).is_file() for c in CLIPS)


def test_replayed_transcripts_meet_thresholds(monkeypatch):
    check_thresholds([(c, replay(c, monkeypatch)[0]) for c in CLIPS])


@pytest.mark.parametrize("clip", CLIPS, ids=lambda c: c["file"])
def test_request_asks_deepgram_for_fillers(clip, monkeypatch):
    _, request = replay(clip, monkeypatch)
    saved = recorded(clip)
    assert request.method == "POST"
    assert (request.url.scheme, request.url.host, request.url.path) == ("https", "api.deepgram.com", "/v1/listen")
    assert request.url.params["filler_words"] == "true"
    assert dict(request.url.params) == saved["params"], "the recording was made with other settings"
    assert hashlib.sha256(request.content).hexdigest() == saved["audio_sha256"], "not this clip's audio"
    assert request.headers["Authorization"] == f"Token {DUMMY}"


@pytest.mark.parametrize("clip", CLIPS, ids=lambda c: c["file"])
def test_timestamps_are_deepgrams_in_ms(clip, monkeypatch):
    result, _ = replay(clip, monkeypatch)
    theirs = recorded(clip)["response"]["results"]["channels"][0]["alternatives"][0]["words"]
    assert [(w.start_ms, w.end_ms, w.conf) for w in result.words] == \
        [(round(w["start"] * 1000), round(w["end"] * 1000), w["confidence"]) for w in theirs]


def _refuses(request):
    raise httpx.ConnectError(f"cannot connect, sent {request.headers['Authorization']}")


def _rejects(request):
    return httpx.Response(401, text=f"bad credentials {request.headers['Authorization']}")


def _garbles(request):
    return httpx.Response(200, json={"echo": request.headers["Authorization"]})


@pytest.mark.parametrize("handler", [_refuses, _rejects, _garbles])
def test_failure_raises_without_the_key(handler, monkeypatch):
    monkeypatch.setenv("DEEPGRAM_API_KEY", DUMMY)
    stt = speech_to_text()
    with pytest.raises(stt.STTError) as caught:
        stt.transcribe(GOLDEN / CLIPS[0]["file"], transport=httpx.MockTransport(handler))
    shown = "".join(traceback.format_exception(caught.value))
    assert DUMMY not in shown


@pytest.mark.live
def test_live_transcripts_meet_thresholds():
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    present = bool(os.environ.get("DEEPGRAM_API_KEY", "").strip())
    assert present, "DEEPGRAM_API_KEY is empty: paste the TEST key into .env"
    stt = speech_to_text()
    results, failure = [], None
    try:
        results = [(c, stt.transcribe(GOLDEN / c["file"])) for c in CLIPS]
    except stt.STTError as e:
        failure = str(e)
    assert failure is None, failure
    check_thresholds(results)
