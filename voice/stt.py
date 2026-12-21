"""Speech to text with Deepgram: fillers kept, a start and end time on every word."""
import dataclasses
import os
import pathlib

import httpx

from db.contract import Word

URL = "https://api.deepgram.com/v1/listen"  # fixed: a setting must not send the key elsewhere
# Deepgram drops "um" and "uh" unless filler_words is on.
# The batch values are today's defaults (the recorded golden replies pin them); the settings
# DEEPGRAM_MODEL, DEEPGRAM_BATCH_LANGUAGE, DEEPGRAM_FILLER_WORDS and DEEPGRAM_PUNCTUATE
# override them from the environment, unset = exactly these values.
PARAMS = {"model": "nova-3", "language": "en", "filler_words": "true", "punctuate": "true"}
DEEPGRAM_KEY_NAME = "DEEPGRAM_API_KEY"
DEEPGRAM_MODEL = PARAMS["model"]
DEEPGRAM_LANGUAGE = PARAMS["language"]  # batch default: English (live STT defaults to multi)
FILLERS = {"um", "uh"}
TIMEOUT = 30


class STTError(RuntimeError):
    """Transcription failed. The message never holds a key."""


def _setting(name, default):
    return os.environ.get(name, "").strip() or default


def _flag(name, default):
    """A true/false Deepgram query value from a setting; a bad value names the setting only."""
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    if raw in ("1", "true", "on"):
        return "true"
    if raw in ("0", "false", "off"):
        return "false"
    raise ValueError(f"{name} must be true or false")


def listen_params():
    """The Deepgram batch request parameters, from settings with today's values as defaults:
    DEEPGRAM_MODEL (nova-3), DEEPGRAM_BATCH_LANGUAGE (en), DEEPGRAM_FILLER_WORDS (true),
    DEEPGRAM_PUNCTUATE (true)."""
    return {"model": _setting("DEEPGRAM_MODEL", DEEPGRAM_MODEL),
            "language": _setting("DEEPGRAM_BATCH_LANGUAGE", DEEPGRAM_LANGUAGE),
            "filler_words": _flag("DEEPGRAM_FILLER_WORDS", PARAMS["filler_words"]),
            "punctuate": _flag("DEEPGRAM_PUNCTUATE", PARAMS["punctuate"])}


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
        with httpx.Client(transport=transport, timeout=TIMEOUT) as client:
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
