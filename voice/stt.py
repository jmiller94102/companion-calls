"""Speech to text with Deepgram: fillers kept, a start and end time on every word.

Every Deepgram value lives in voice/deepgram.py (today's values are the defaults); this
module is the batch request: one WAV's bytes to Deepgram's REST /v1/listen endpoint.
"""
import dataclasses
import os
import pathlib

import httpx

from db.contract import Word
from voice import deepgram

URL = deepgram.URL  # fixed: a setting must not send the key elsewhere
# Today's batch parameters (unset settings): model, language, filler_words, punctuate.
# listen_params() reads them from voice/deepgram.py's settings, unset = exactly these.
PARAMS = {"model": deepgram.DEEPGRAM_MODEL, "language": deepgram.DEEPGRAM_BATCH_LANGUAGE,
          "filler_words": deepgram.DEEPGRAM_FILLER_WORDS, "punctuate": deepgram.DEEPGRAM_PUNCTUATE}
DEEPGRAM_KEY_NAME = "DEEPGRAM_API_KEY"
DEEPGRAM_MODEL = PARAMS["model"]
DEEPGRAM_LANGUAGE = PARAMS["language"]  # batch default: English (live STT defaults to multi)
FILLERS = {"um", "uh"}
TIMEOUT = deepgram.DEEPGRAM_TIMEOUT_S


class STTError(RuntimeError):
    """Transcription failed. The message never holds a key."""


def listen_params():
    """The Deepgram batch request parameters, from settings with today's values as defaults:
    DEEPGRAM_MODEL (nova-3), DEEPGRAM_BATCH_LANGUAGE (en), DEEPGRAM_FILLER_WORDS (true),
    DEEPGRAM_PUNCTUATE (true); plus DEEPGRAM_KEYTERMS_COMMUNITY (keyterm),
    DEEPGRAM_REDACT_USAGE (redact_usage) and DEEPGRAM_OPT_OUT (mip_opt_out) when on."""
    return deepgram.batch_params()


@dataclasses.dataclass
class Transcript:
    text: str  # punctuated, fillers kept
    words: list[Word]  # times are milliseconds from the start of the audio
    punctuated: list[str] = dataclasses.field(default_factory=list)  # each word as written


def _scrubbed(text):
    for name, value in os.environ.items():
        if name.endswith("_API_KEY") and value.strip():
            text = text.replace(value.strip(), "***")
    return text[:300]


def is_error_reply(body):
    """Deepgram's error body: err_code and err_msg (and request_id), no results."""
    return isinstance(body, dict) and "results" not in body and (
        "err_code" in body or "err_msg" in body)


def from_reply(body):
    """The transcript in one Deepgram reply, just received or saved earlier.
    An error body raises STTError without the key."""
    if is_error_reply(body):
        raise STTError(f"Deepgram: {_scrubbed(str(body.get('err_code', '')))}: "
                       f"{_scrubbed(str(body.get('err_msg', '')))}")
    best = body["results"]["channels"][0]["alternatives"][0]
    words = []
    for item in best["words"]:
        word = item.get("punctuated_word", item["word"]).strip('.,!?;:"')
        words.append(Word(word=word, start_ms=round(item["start"] * 1000), end_ms=round(item["end"] * 1000),
                          conf=item["confidence"], filler=item["word"].lower() in FILLERS))
    return Transcript(text=best["transcript"], words=words,
                      punctuated=[i.get("punctuated_word", i["word"]) for i in best["words"]])


def transcribe_bytes(audio, key_name=DEEPGRAM_KEY_NAME, transport=None):
    """The transcript of one wav file's bytes (the listening slot's audio in -> words with
    timings). Takes the key's name; `transport` replaces the network."""
    if not os.environ.get(key_name, "").strip():
        raise STTError(f"{key_name} is empty")
    failure = None
    try:
        with httpx.Client(transport=transport, timeout=deepgram.timeout_seconds()) as client:
            response = client.post(URL, params=listen_params(), content=audio, headers={
                "Authorization": f"Token {os.environ[key_name].strip()}", "Content-Type": "audio/wav"})
        response.raise_for_status()
        return from_reply(response.json())
    except Exception as e:
        failure = _scrubbed(f"{type(e).__name__}: {e}")
    # Raised outside the except block, so the original error and its headers are not chained.
    raise STTError(f"Deepgram: {failure}")


def transcribe(wav_path, key_name=DEEPGRAM_KEY_NAME, transport=None):
    """The transcript of one wav file. Takes the key's name; `transport` replaces the network."""
    return transcribe_bytes(pathlib.Path(wav_path).read_bytes(), key_name=key_name,
                            transport=transport)
