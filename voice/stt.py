"""Speech to text with Deepgram: fillers kept, a start and end time on every word."""
import dataclasses
import os
import pathlib

import httpx

from db.contract import Word

URL = "https://api.deepgram.com/v1/listen"  # fixed: a setting must not send the key elsewhere
# Deepgram drops "um" and "uh" unless filler_words is on.
PARAMS = {"model": "nova-3", "language": "en", "filler_words": "true", "punctuate": "true"}
FILLERS = {"um", "uh"}
TIMEOUT = 30


class STTError(RuntimeError):
    """Transcription failed. The message never holds a key."""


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


def transcribe(wav_path, key_name="DEEPGRAM_API_KEY", transport=None):
    """The transcript of one wav file. Takes the key's name; `transport` replaces the network."""
    audio = pathlib.Path(wav_path).read_bytes()
    if not os.environ.get(key_name, "").strip():
        raise STTError(f"{key_name} is empty")
    failure = None
    try:
        with httpx.Client(transport=transport, timeout=TIMEOUT) as client:
            response = client.post(URL, params=PARAMS, content=audio, headers={
                "Authorization": f"Token {os.environ[key_name].strip()}", "Content-Type": "audio/wav"})
        response.raise_for_status()
        return from_reply(response.json())
    except Exception as e:
        failure = _scrubbed(f"{type(e).__name__}: {e}")
    # Raised outside the except block, so the original error and its headers are not chained.
    raise STTError(f"Deepgram: {failure}")
